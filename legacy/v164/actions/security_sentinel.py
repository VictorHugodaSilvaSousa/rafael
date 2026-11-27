"""Opt-in local security monitors for Rafael.

The monitors are advisory and defensive. They never unlock Windows, change
passwords, or treat face recognition as authentication. Webcam and Bluetooth
workers are disabled by default and use bounded polling to remain lightweight.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

try:
    import cv2
except Exception:  # pragma: no cover - optional hardware dependency
    cv2 = None

try:
    import requests
except Exception:  # pragma: no cover - optional network dependency
    requests = None

from memory.config_manager import load_api_keys
from actions.security_actions import secure_leave

_LOCK = threading.RLock()
_WORKERS: dict[str, threading.Thread] = {}
_STOPS: dict[str, threading.Event] = {}
_LAST_LOGIN_MARK = 0.0
_CALLBACKS: dict[str, Callable[..., Any] | None] = {
    "pause": None,
    "resume": None,
    "alert": None,
}


def set_callbacks(*, pause: Callable[..., Any] | None = None,
                  resume: Callable[..., Any] | None = None,
                  alert: Callable[..., Any] | None = None) -> None:
    """Register safe local callbacks without starting any monitor."""
    _CALLBACKS.update(pause=pause, resume=resume, alert=alert)


def _cfg() -> dict[str, Any]:
    cfg = load_api_keys()
    return cfg if isinstance(cfg, dict) else {}


def _notify(message: str) -> None:
    callback = _CALLBACKS.get("alert")
    if callback:
        try:
            callback(message)
            return
        except Exception:
            pass
    print(f"[Security] {message}")


def _telegram_send_photo(path: str, caption: str = "Alerta do Rafael") -> dict[str, Any]:
    telegram = _cfg().get("telegram") or {}
    token = str(telegram.get("bot_token", "")).strip()
    chat_id = str(telegram.get("chat_id", "")).strip()
    if not token or not chat_id:
        return {"ok": False, "configured": False, "message": "Telegram não configurado; a foto não foi enviada."}
    if requests is None:
        return {"ok": False, "configured": True, "message": "requests não está disponível."}
    try:
        with open(path, "rb") as photo:
            response = requests.post(
                f"https://api.telegram.org/bot{token}/sendPhoto",
                data={"chat_id": chat_id, "caption": caption[:900]},
                files={"photo": photo},
                timeout=10,
            )
        if response.ok:
            return {"ok": True, "configured": True}
        return {"ok": False, "configured": True, "message": f"Telegram respondeu HTTP {response.status_code}."}
    except Exception as exc:
        return {"ok": False, "configured": True, "message": f"Falha ao enviar Telegram: {exc}"}


def _capture_motion(camera_index: int = 0, *, send_telegram: bool = False) -> dict[str, Any]:
    if cv2 is None:
        return {"ok": False, "message": "OpenCV não está instalado."}
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        return {"ok": False, "message": "Webcam indisponível ou sem permissão."}
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        ok, frame = cap.read()
        if not ok or frame is None:
            return {"ok": False, "message": "Não foi possível capturar um quadro."}
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (320, 180), interpolation=cv2.INTER_AREA)
        return {"ok": True, "frame": frame, "small": small, "send_telegram": send_telegram}
    finally:
        cap.release()


def _motion_worker(stop: threading.Event, camera_index: int, interval: float, cooldown: float,
                   send_telegram: bool, duration_seconds: float) -> None:
    if cv2 is None:
        _notify("Sentinela de webcam indisponível: OpenCV não está instalado.")
        return
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        _notify("Sentinela de webcam indisponível: câmera sem acesso.")
        return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
    previous = None
    last_alert = 0.0
    deadline = time.monotonic() + max(1.0, float(duration_seconds))
    try:
        while not stop.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _notify("Sentinela de webcam encerrada ao fim da duração solicitada.")
                break
            if stop.wait(min(max(0.5, interval), remaining)):
                break
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (320, 180), interpolation=cv2.INTER_AREA)
            gray = cv2.GaussianBlur(gray, (9, 9), 0)
            if previous is None:
                previous = gray
                continue
            delta = cv2.absdiff(previous, gray)
            changed = float((delta > 25).mean())
            previous = gray
            now = time.monotonic()
            if changed < 0.035 or now - last_alert < cooldown:
                continue
            last_alert = now
            _notify("Movimento detectado pela sentinela de webcam.")
            if not send_telegram:
                continue
            temp_path = ""
            try:
                with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                    temp_path = tmp.name
                cv2.imwrite(temp_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                outcome = _telegram_send_photo(temp_path, "Movimento detectado pela sentinela do Rafael")
                if not outcome.get("ok"):
                    _notify(outcome.get("message", "Foto não enviada ao Telegram."))
            finally:
                if temp_path:
                    try:
                        os.unlink(temp_path)
                    except OSError:
                        pass
    finally:
        cap.release()


def _start_worker(name: str, target: Callable[..., Any], args: tuple[Any, ...]) -> dict[str, Any]:
    with _LOCK:
        if name in _WORKERS and _WORKERS[name].is_alive():
            return {"ok": True, "running": True, "message": f"Monitor {name} já estava ativo."}
        stop = threading.Event()
        worker = threading.Thread(target=target, args=(stop, *args), name=f"rafael-{name}", daemon=True)
        _STOPS[name] = stop
        _WORKERS[name] = worker
        worker.start()
    return {"ok": True, "running": True, "monitor": name}


def _stop_worker(name: str) -> dict[str, Any]:
    with _LOCK:
        stop = _STOPS.pop(name, None)
        worker = _WORKERS.pop(name, None)
    if stop:
        stop.set()
    if worker and worker.is_alive() and worker is not threading.current_thread():
        worker.join(timeout=1.5)
    return {"ok": True, "running": False, "monitor": name}


def webcam_sentinel(action: str = "status", camera_index: int = 0,
                    send_telegram: bool = False, confirmed: bool = False,
                    duration_minutes: int = 10) -> dict[str, Any]:
    action = str(action).lower().strip()
    if action == "status":
        return {
            "ok": True,
            "running": bool(_WORKERS.get("webcam") and _WORKERS["webcam"].is_alive()),
            "telegram_configured": bool((_cfg().get("telegram") or {}).get("bot_token")),
            "default_duration_minutes": 10,
            "max_duration_minutes": 60,
        }
    if action == "stop":
        return _stop_worker("webcam")
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ativar câmera e, se solicitado, envio ao Telegram."}
        index = max(0, int(camera_index))
        try:
            minutes = int(duration_minutes)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Duração inválida; informe de 1 a 60 minutos."}
        if not 1 <= minutes <= 60:
            return {"ok": False, "message": "A sentinela aceita duração entre 1 e 60 minutos."}
        # Probe synchronously before reporting success. The worker is daemonized
        # and may exit immediately when cv2 is absent or the camera is blocked;
        # starting it blindly used to produce a false "monitor active" status.
        probe = _capture_motion(index, send_telegram=False)
        if not probe.get("ok"):
            return {
                "ok": False,
                "running": False,
                "monitor": "webcam",
                "message": str(probe.get("message") or "Webcam indisponível."),
            }
        result = _start_worker("webcam", _motion_worker, (index, 2.0, 30.0, bool(send_telegram), minutes * 60.0))
        result.update({"duration_minutes": minutes, "message": f"Sentinela iniciada por até {minutes} minuto(s)."})
        return result
    if action == "snapshot":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True}
        result = _capture_motion(max(0, int(camera_index)), send_telegram=send_telegram)
        frame = result.pop("frame", None)
        result.pop("small", None)
        if frame is not None and send_telegram:
            temp_path = ""
            try:
                with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                    temp_path = tmp.name
                cv2.imwrite(temp_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                result["telegram"] = _telegram_send_photo(temp_path, "Captura solicitada do Rafael")
            finally:
                if temp_path:
                    try:
                        os.unlink(temp_path)
                    except OSError:
                        pass
        return result
    return {"ok": False, "message": "Ação inválida: use status, start, stop ou snapshot."}


def _login_failures_windows() -> dict[str, Any]:
    # Static PowerShell query; no user input is interpolated.
    script = "Get-WinEvent -FilterHashtable @{LogName='Security';Id=4625} -MaxEvents 5 | Select-Object TimeCreated,Id,Message | ConvertTo-Json -Compress"
    try:
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=8)
        if result.returncode != 0:
            return {"ok": False, "message": "Não foi possível ler o log de segurança do Windows; execute com permissões adequadas."}
        text = result.stdout.strip()
        if not text:
            return {"ok": True, "count": 0, "events": []}
        data = json.loads(text)
        events = data if isinstance(data, list) else [data]
        return {"ok": True, "count": len(events), "events": [{"time": str(e.get("TimeCreated", "")), "id": e.get("Id")} for e in events]}
    except Exception as exc:
        return {"ok": False, "message": f"Falha ao consultar log do Windows: {exc}"}


def login_failures() -> dict[str, Any]:
    if platform.system() == "Windows":
        return _login_failures_windows()
    if shutil.which("journalctl"):
        try:
            result = subprocess.run(["journalctl", "_COMM=sshd", "--grep", "Failed", "-n", "5", "--no-pager"], capture_output=True, text=True, timeout=8)
            lines = [line for line in result.stdout.splitlines() if line.strip()]
            return {"ok": True, "count": len(lines), "events": lines}
        except Exception as exc:
            return {"ok": False, "message": f"Falha ao consultar journal: {exc}"}
    return {"ok": False, "message": "Auditoria de login não disponível neste sistema."}


def _beep() -> None:
    try:
        if platform.system() == "Windows":
            import winsound
            winsound.Beep(880, 180)
        else:
            print("\a", end="", flush=True)
    except Exception:
        pass


def login_alert(confirmed: bool = False) -> dict[str, Any]:
    global _LAST_LOGIN_MARK
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de consultar e alertar sobre tentativas de login."}
    result = login_failures()
    if result.get("ok") and result.get("count", 0) > 0:
        _beep()
        _notify(f"Foram encontradas {result['count']} tentativas de login falhas recentes.")
    _LAST_LOGIN_MARK = time.time()
    return result | {"last_checked": _LAST_LOGIN_MARK}


def proximity_check(address: str = "") -> dict[str, Any]:
    address = str(address or (_cfg().get("proximity") or {}).get("bluetooth_address", "")).strip()
    if not address or not re.fullmatch(r"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}", address):
        return {"ok": False, "supported": False, "message": "Configure um endereço Bluetooth no formato AA:BB:CC:DD:EE:FF."}
    if platform.system() != "Linux" or not shutil.which("bluetoothctl"):
        return {
            "ok": False,
            "supported": False,
            "message": "A verificação Bluetooth leve usa bluetoothctl no Linux. Nesta instalação ela não mede RSSI, não estima metros e não inicia automaticamente no Windows.",
        }
    try:
        result = subprocess.run(["bluetoothctl", "info", address], capture_output=True, text=True, timeout=5)
        connected = bool(re.search(r"^\s*Connected:\s*yes\s*$", result.stdout, re.I | re.M))
        return {"ok": True, "supported": True, "address": address, "connected": connected}
    except Exception as exc:
        return {"ok": False, "supported": True, "message": f"Falha ao consultar Bluetooth: {exc}"}


def auto_lock_check(address: str = "", confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de permitir bloqueio automático por proximidade."}
    result = proximity_check(address)
    if result.get("ok") and result.get("supported") and not result.get("connected"):
        return result | {"action": "lock_required", "lock": secure_leave(True)}
    return result | {"action": "none"}


def face_presence(camera_index: int = 0) -> dict[str, Any]:
    """Advisory face check only; it never authorizes commands or unlocks a session."""
    try:
        from actions.face_registry import recognize_camera
        result = recognize_camera(camera_index=max(0, int(camera_index)))
        return {"ok": True, "advisory_only": True, "result": result}
    except Exception as exc:
        return {"ok": False, "advisory_only": True, "message": f"Reconhecimento facial indisponível: {exc}"}


def _proximity_worker(stop: threading.Event, address: str) -> None:
    """Poll Bluetooth conservatively; never locks before seeing a connected state."""
    saw_connected = False
    disconnected_since = None
    while not stop.wait(10.0):
        result = proximity_check(address)
        if not result.get("ok") or not result.get("supported"):
            continue
        if result.get("connected"):
            saw_connected = True
            disconnected_since = None
            continue
        if not saw_connected:
            continue
        disconnected_since = disconnected_since or time.monotonic()
        if time.monotonic() - disconnected_since >= 20.0:
            _notify("O celular saiu do alcance Bluetooth; bloqueando a sessão por segurança.")
            secure_leave(True)
            stop.set()
            break


def _presence_worker(stop: threading.Event, camera_index: int) -> None:
    if cv2 is None or not callable(getattr(cv2, "VideoCapture", None)):
        _notify("Monitor de presença indisponível: OpenCV não está instalado.")
        return
    # Keep one detector implementation in the project. The registry validates
    # incomplete wheels and resolves cascade paths without touching the UI.
    try:
        from actions.face_registry import _detector as _registry_detector
        detector = _registry_detector()
    except Exception as exc:
        _notify(f"Monitor de presença indisponível: {exc}")
        return
    cap = cv2.VideoCapture(max(0, int(camera_index)))
    if not cap.isOpened():
        _notify("Monitor de presença indisponível: webcam sem acesso.")
        return
    absent_since = None
    paused = False
    try:
        while not stop.wait(10.0):
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (320, 180), interpolation=cv2.INTER_AREA)
            faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30))
            if len(faces):
                absent_since = None
                if paused:
                    callback = _CALLBACKS.get("resume")
                    if callback:
                        try:
                            callback()
                        except Exception:
                            pass
                    paused = False
                continue
            absent_since = absent_since or time.monotonic()
            if not paused and time.monotonic() - absent_since >= 120.0:
                callback = _CALLBACKS.get("pause")
                try:
                    if callback:
                        callback()
                    else:
                        from actions.computer_settings import pause_video
                        pause_video()
                    paused = True
                    _notify("Nenhum rosto foi detectado por dois minutos; a mídia foi pausada.")
                except Exception as exc:
                    _notify(f"Não foi possível pausar a mídia: {exc}")
    finally:
        cap.release()


def auto_lock_monitor(action: str = "status", address: str = "", confirmed: bool = False) -> dict[str, Any]:
    action = str(action).lower().strip()
    if action == "status":
        return {"ok": True, "running": bool(_WORKERS.get("proximity") and _WORKERS["proximity"].is_alive())}
    if action == "stop":
        return _stop_worker("proximity")
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ativar o auto-lock por Bluetooth."}
        address = str(address or (_cfg().get("proximity") or {}).get("bluetooth_address", "")).strip()
        check = proximity_check(address)
        if not check.get("ok") or not check.get("supported"):
            return check | {"running": False}
        if not check.get("connected"):
            return {"ok": False, "running": False, "message": "O celular não está conectado; o monitor não foi iniciado para evitar bloqueio imediato."}
        return _start_worker("proximity", _proximity_worker, (address,))
    return {"ok": False, "message": "Ação inválida: use status, start ou stop."}


def presence_watch(action: str = "status", camera_index: int = 0, confirmed: bool = False) -> dict[str, Any]:
    """Start a low-rate advisory presence watcher; pause/resume callbacks are optional."""
    if action == "status":
        return {"ok": True, "running": bool(_WORKERS.get("presence") and _WORKERS["presence"].is_alive()), "advisory_only": True}
    if action == "stop":
        return _stop_worker("presence")
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True}
        result = _start_worker("presence", _presence_worker, (max(0, int(camera_index)),))
        result.update({"advisory_only": True, "message": "Monitor de presença iniciado em baixa frequência; ele não autentica nem desbloqueia o PC."})
        return result
    return {"ok": False, "message": "Ação inválida: use status, start ou stop."}
