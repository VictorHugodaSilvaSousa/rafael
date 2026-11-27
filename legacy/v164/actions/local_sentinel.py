"""Sentinela Local do Rafael.

Monitores defensivos, locais e opt-in. O arquivo não inicia workers na
importação e não executa bloqueios, encerramentos, limpezas ou alterações de
energia sem uma confirmação explícita recebida pelo dispatcher.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import platform
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import psutil

from memory.config_manager import BASE_DIR

_STATE_PATH = BASE_DIR / "memory" / "sentinel_state.json"
_ALERTS_PATH = BASE_DIR / "memory" / "sentinel_alerts.json"
_PID_PATH = BASE_DIR / "memory" / "sentinel_agent.pid"
_LOCK = threading.RLock()
_STOP = threading.Event()
_WORKER: threading.Thread | None = None
_ALERT_CALLBACK: Callable[[str], None] | None = None
_MAX_ALERTS = 120
_MIN_INTERVAL = 10.0
_MAX_INTERVAL = 300.0
_WINDOW_EVENTS_STOP = threading.Event()
_WINDOW_EVENTS_WORKER: threading.Thread | None = None

_MONITORS = {
    "network", "ports", "processes", "thermal", "clipboard", "usb",
    "display", "audio_jack", "microphone", "watchdog", "idle_automations",
}
_SENSITIVE_PATTERNS = (
    re.compile(r"-----BEGIN (?:[A-Z ]+)?PRIVATE KEY-----", re.I),
    re.compile(r"(?i)\b(?:api[_-]?key|token|secret|senha|password)\b\s*[:=]\s*\S{8,}"),
    re.compile(r"\b(?:sk|ghp|github_pat)_[A-Za-z0-9_-]{16,}\b"),
)


def _default_state() -> dict[str, Any]:
    return {
        "version": 1,
        "enabled": False,
        "start_with_windows": False,
        "interval_seconds": 15.0,
        "monitors": {name: False for name in sorted(_MONITORS)},
        "clipboard": {"clear_after_seconds": 30, "auto_clear": False},
        "audio": {"microphone_gatekeeper": False, "loopback_capture": False},
        "updated_at": 0.0,
    }


def _read_json(path: Path, fallback: Any) -> Any:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value
    except Exception:
        return fallback


def _atomic_write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def _sanitize_state(value: Any) -> dict[str, Any]:
    result = _default_state()
    if not isinstance(value, dict):
        return result
    result["enabled"] = bool(value.get("enabled", False))
    result["start_with_windows"] = bool(value.get("start_with_windows", False))
    try:
        result["interval_seconds"] = min(_MAX_INTERVAL, max(_MIN_INTERVAL, float(value.get("interval_seconds", 15.0))))
    except (TypeError, ValueError):
        pass
    provided = value.get("monitors")
    if isinstance(provided, dict):
        result["monitors"] = {name: bool(provided.get(name, False)) for name in sorted(_MONITORS)}
    clip = value.get("clipboard")
    if isinstance(clip, dict):
        try:
            result["clipboard"]["clear_after_seconds"] = min(300, max(10, int(clip.get("clear_after_seconds", 30))))
        except (TypeError, ValueError):
            pass
        # A limpeza automática é deliberadamente bloqueada; somente o contador e
        # o aviso são persistidos. A ação de limpar requer confirmação no momento.
        result["clipboard"]["auto_clear"] = False
    audio = value.get("audio")
    if isinstance(audio, dict):
        result["audio"]["microphone_gatekeeper"] = bool(audio.get("microphone_gatekeeper", False))
        result["audio"]["loopback_capture"] = bool(audio.get("loopback_capture", False))
    result["updated_at"] = float(value.get("updated_at", 0.0) or 0.0)
    return result


def load_state() -> dict[str, Any]:
    return _sanitize_state(_read_json(_STATE_PATH, _default_state()))


def _save_state(value: dict[str, Any]) -> dict[str, Any]:
    cleaned = _sanitize_state(value)
    cleaned["updated_at"] = time.time()
    _atomic_write(_STATE_PATH, cleaned)
    return cleaned


def set_alert_callback(callback: Callable[[str], None] | None) -> None:
    """Register the UI callback without starting the agent."""
    global _ALERT_CALLBACK
    _ALERT_CALLBACK = callback


def _mask(value: str) -> str:
    compact = " ".join(str(value or "").split())
    if not compact:
        return ""
    if len(compact) <= 8:
        return "[mascarado]"
    return f"{compact[:3]}…{compact[-3:]}"


def _append_alert(kind: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    alert = {
        "at": round(time.time(), 3),
        "kind": str(kind)[:40],
        "message": str(message)[:500],
        "details": details or {},
    }
    with _LOCK:
        current = _read_json(_ALERTS_PATH, [])
        events = current if isinstance(current, list) else []
        events.append(alert)
        _atomic_write(_ALERTS_PATH, events[-_MAX_ALERTS:])
    callback = _ALERT_CALLBACK
    if callback:
        try:
            callback(alert["message"])
        except Exception:
            pass
    return alert


def recent_alerts(limit: int = 25) -> dict[str, Any]:
    try:
        cleaned_limit = max(1, min(int(limit), _MAX_ALERTS))
    except (TypeError, ValueError):
        cleaned_limit = 25
    events = _read_json(_ALERTS_PATH, [])
    if not isinstance(events, list):
        events = []
    return {"ok": True, "events": list(reversed(events[-cleaned_limit:]))}


def _process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def _claim_agent() -> bool:
    with _LOCK:
        current = _read_json(_PID_PATH, {})
        prior = int(current.get("pid", 0) or 0) if isinstance(current, dict) else 0
        if prior and prior != os.getpid() and _process_alive(prior):
            return False
        _atomic_write(_PID_PATH, {"pid": os.getpid(), "started_at": time.time()})
        return True


def _release_agent() -> None:
    with _LOCK:
        current = _read_json(_PID_PATH, {})
        if isinstance(current, dict) and int(current.get("pid", 0) or 0) == os.getpid():
            try:
                _PID_PATH.unlink()
            except OSError:
                pass


def _route_snapshot() -> dict[str, Any]:
    active = []
    try:
        stats = psutil.net_if_stats()
        for name, value in sorted(stats.items()):
            if value.isup:
                active.append(name)
    except Exception:
        pass
    gateway = ""
    if platform.system() == "Windows":
        try:
            result = subprocess.run(["route", "print", "-4"], capture_output=True, text=True, timeout=4)
            for line in result.stdout.splitlines():
                bits = line.split()
                if len(bits) >= 4 and bits[0] == "0.0.0.0" and bits[1] == "0.0.0.0":
                    gateway = bits[2]
                    break
        except Exception:
            pass
    return {"interfaces": active, "gateway": gateway}


def _socket_snapshot() -> dict[str, Any]:
    listening: set[str] = set()
    established: set[str] = set()
    try:
        for item in psutil.net_connections(kind="inet"):
            status = str(item.status or "")
            if status == psutil.CONN_LISTEN and item.laddr:
                listening.add(str(item.laddr.port))
            elif status == psutil.CONN_ESTABLISHED and item.raddr:
                established.add(f"{item.raddr.ip}:{item.raddr.port}")
    except (psutil.AccessDenied, OSError):
        return {"available": False, "listening": [], "established": []}
    return {"available": True, "listening": sorted(listening), "established": sorted(established)}


def network_snapshot() -> dict[str, Any]:
    """Return one local network snapshot without enabling any sentinel worker."""
    route = _route_snapshot()
    sockets = _socket_snapshot()
    return {
        "ok": True,
        "interfaces": route["interfaces"],
        "gateway": route["gateway"],
        "listening_ports": sockets["listening"],
        "listening_ports_available": bool(sockets["available"]),
        "established_connection_count": len(sockets["established"]),
        "note": "Consulta pontual local; ela não ativa a Sentinela nem envia dados pela rede.",
    }


def _process_snapshot() -> dict[int, dict[str, str]]:
    result: dict[int, dict[str, str]] = {}
    for item in psutil.process_iter(["pid", "name", "exe", "username"]):
        try:
            data = item.info
            result[int(data["pid"])] = {
                "name": _mask(str(data.get("name") or "processo")),
                "exe": _mask(str(data.get("exe") or "")),
                "user": _mask(str(data.get("username") or "")),
            }
        except (psutil.AccessDenied, psutil.NoSuchProcess, TypeError, ValueError):
            continue
    return result


def _temperature_snapshot() -> float | None:
    try:
        from actions.system_monitor import get_system_status
        value = get_system_status().get("cpu_temp_c")
        return float(value) if value is not None else None
    except Exception:
        return None


def _clipboard_fingerprint() -> tuple[str, bool]:
    try:
        import pyperclip
        text = str(pyperclip.paste() or "")
    except Exception:
        return "", False
    digest = hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest() if text else ""
    return digest, any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS)


def _audio_devices_snapshot() -> dict[str, Any]:
    """Read audio device metadata without opening an input or output stream."""
    try:
        import sounddevice as sd
        defaults = list(sd.default.device)
        devices = sd.query_devices()
        selected: dict[str, str] = {}
        for label, index in (("input", defaults[0]), ("output", defaults[1])):
            try:
                numeric = int(index)
                selected[label] = _mask(str(devices[numeric].get("name", ""))) if numeric >= 0 else ""
            except (IndexError, KeyError, TypeError, ValueError):
                selected[label] = ""
        return {"available": True, "devices": selected}
    except Exception:
        return {"available": False, "devices": {}}


def audio_input_diagnostics() -> dict[str, Any]:
    """Show local endpoint metadata; it never records or transmits audio."""
    snapshot = _audio_devices_snapshot()
    return {
        "ok": bool(snapshot["available"]),
        "recording": False,
        "loopback": False,
        "pipeline_changed": False,
        "devices": snapshot["devices"],
        "message": (
            "Diagnóstico de dispositivos disponível; o Rafael não abriu o microfone nem alterou o pipeline PCM."
            if snapshot["available"] else "Não foi possível consultar os dispositivos de áudio neste sistema."
        ),
    }


def _windows_events_supported() -> bool:
    if platform.system() != "Windows":
        return False
    try:
        import win32api  # noqa: F401
        import win32con  # noqa: F401
        import win32gui  # noqa: F401
        return True
    except Exception:
        return False


def _windows_event_worker(stop: threading.Event) -> None:
    """Receive WM_DEVICECHANGE and power broadcasts with a hidden message window."""
    if not _windows_events_supported():
        _append_alert("windows_events", "Eventos de USB e energia não disponíveis: o suporte opcional do Windows não está instalado.")
        return
    try:
        import win32api
        import win32con
        import win32gui

        class_name = f"RafaelSentinelaEvents{os.getpid()}"
        window_class = win32gui.WNDCLASS()
        window_class.hInstance = win32api.GetModuleHandle(None)
        window_class.lpszClassName = class_name

        def _window_proc(_handle: int, message: int, w_param: int, _l_param: int) -> int:
            state = load_state()
            if message == 0x0219 and state["enabled"] and state["monitors"].get("usb"):
                if w_param == 0x8000:
                    _append_alert("usb", "Um dispositivo USB ou Plug-and-Play foi conectado. Nenhum conteúdo do dispositivo foi aberto.")
                elif w_param == 0x8004:
                    _append_alert("usb", "Um dispositivo USB ou Plug-and-Play foi removido.")
            elif message == 0x0218 and state["enabled"] and state["monitors"].get("display"):
                # O Windows notifica energia do sistema; não é uma prova de que um
                # monitor específico foi ligado. A mensagem é mantida prudente.
                if w_param in {4, 7, 18}:
                    _append_alert("display", "O Windows informou uma mudança de energia ou retomada. Nenhuma configuração de tela foi alterada.")
            return win32gui.DefWindowProc(_handle, message, w_param, _l_param)

        window_class.lpfnWndProc = _window_proc
        atom = win32gui.RegisterClass(window_class)
        handle = win32gui.CreateWindow(atom, class_name, 0, 0, 0, 0, 0, 0, 0, window_class.hInstance, None)
        try:
            while not stop.wait(0.25):
                win32gui.PumpWaitingMessages()
        finally:
            win32gui.DestroyWindow(handle)
            try:
                win32gui.UnregisterClass(class_name, window_class.hInstance)
            except Exception:
                pass
    except Exception as exc:
        _append_alert("windows_events", f"O monitor de eventos do Windows foi interrompido: {type(exc).__name__}.")


def _sync_windows_events(state: dict[str, Any]) -> None:
    global _WINDOW_EVENTS_WORKER
    wants_events = bool(state["enabled"] and (state["monitors"].get("usb") or state["monitors"].get("display")))
    with _LOCK:
        active = bool(_WINDOW_EVENTS_WORKER and _WINDOW_EVENTS_WORKER.is_alive())
        if wants_events and not active:
            _WINDOW_EVENTS_STOP.clear()
            _WINDOW_EVENTS_WORKER = threading.Thread(
                target=_windows_event_worker,
                args=(_WINDOW_EVENTS_STOP,),
                daemon=True,
                name="rafael-windows-events",
            )
            _WINDOW_EVENTS_WORKER.start()
        elif not wants_events and active:
            _WINDOW_EVENTS_STOP.set()


def clear_sensitive_clipboard(confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de limpar a área de transferência."}
    try:
        import pyperclip
        pyperclip.copy("")
        _append_alert("clipboard", "A área de transferência foi limpa após confirmação.")
        return {"ok": True, "cleared": True}
    except Exception as exc:
        return {"ok": False, "cleared": False, "message": f"Não foi possível limpar a área de transferência: {exc}"}


def process_guard(action: str = "inspect", pid: Any = 0, confirmed: bool = False) -> dict[str, Any]:
    """Inspect, suspend or terminate one user-selected process after confirmation."""
    action = str(action or "inspect").strip().lower()
    try:
        process_id = int(pid)
    except (TypeError, ValueError):
        return {"ok": False, "message": "Informe um identificador de processo válido."}
    if process_id in {0, 4, os.getpid()}:
        return {"ok": False, "message": "O Rafael não permite alterar um processo crítico ou o próprio processo da Sentinela."}
    try:
        process = psutil.Process(process_id)
        details = {
            "pid": process.pid,
            "name": _mask(process.name()),
            "exe": _mask(process.exe() if process.exe() else ""),
            "status": process.status(),
        }
    except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
        return {"ok": False, "message": f"Processo indisponível para inspeção: {exc}"}
    if action == "inspect":
        return {"ok": True, "process": details, "advisory_only": True}
    if action not in {"suspend", "terminate"}:
        return {"ok": False, "message": "Ação inválida: use inspect, suspend ou terminate."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "process": details, "message": "Confirme antes de suspender ou encerrar este processo."}
    try:
        if action == "suspend":
            process.suspend()
            message = "Processo suspenso após confirmação; revise-o antes de liberar novamente."
        else:
            process.terminate()
            message = "Sinal de encerramento enviado após confirmação."
        _append_alert("process_action", message, {"pid": process_id, "action": action})
        return {"ok": True, "process": details, "action": action, "message": message}
    except (psutil.AccessDenied, psutil.NoSuchProcess) as exc:
        return {"ok": False, "process": details, "message": f"Não foi possível executar a ação: {exc}"}


def network_firewall_rule(action: str = "status", ip: str = "", confirmed: bool = False) -> dict[str, Any]:
    """Create or remove a narrowly scoped Windows Firewall block rule for one IP."""
    action = str(action or "status").strip().lower()
    if action == "status":
        return {"ok": True, "supported": platform.system() == "Windows", "message": "O Rafael só cria regras de IP específicas; ele não isola a máquina automaticamente."}
    if action not in {"block_ip", "unblock_ip"}:
        return {"ok": False, "message": "Ação inválida: use status, block_ip ou unblock_ip."}
    try:
        address = str(ipaddress.ip_address(str(ip).strip()))
    except ValueError:
        return {"ok": False, "message": "Informe um endereço IPv4 ou IPv6 válido."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "ip": address, "message": "Confirme antes de alterar uma regra de firewall."}
    if platform.system() != "Windows":
        return {"ok": False, "supported": False, "message": "A regra de firewall desta Sentinela foi projetada para Windows."}
    rule_name = f"RafaelSentinelaBlock-{hashlib.sha256(address.encode()).hexdigest()[:12]}"
    command = (
        ["netsh", "advfirewall", "firewall", "add", "rule", f"name={rule_name}", "dir=in", "action=block", f"remoteip={address}"]
        if action == "block_ip"
        else ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={rule_name}"]
    )
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "ip": address, "message": f"Não foi possível alterar a regra de firewall: {exc}"}
    if result.returncode != 0:
        return {"ok": False, "ip": address, "message": "O Windows recusou a regra de firewall. Talvez seja necessário executar o Rafael com privilégios adequados."}
    verb = "bloqueado" if action == "block_ip" else "desbloqueado"
    _append_alert("firewall", f"IP {verb} por regra local confirmada.", {"ip": address, "rule": rule_name})
    return {"ok": True, "ip": address, "rule": rule_name, "action": action}


def thermal_profile(action: str = "status", confirmed: bool = False) -> dict[str, Any]:
    """Read or switch between Windows Balanced and Power Saver plans after confirmation."""
    action = str(action or "status").strip().lower()
    if action not in {"status", "power_saver", "balanced"}:
        return {"ok": False, "message": "Ação inválida: use status, power_saver ou balanced."}
    temperature = _temperature_snapshot()
    if platform.system() != "Windows":
        return {"ok": True, "supported": False, "cpu_temp_c": temperature, "message": "O perfil térmico automático desta versão está disponível somente no Windows."}
    if action == "status":
        try:
            result = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=5)
            plan = result.stdout.strip() if result.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            plan = ""
        return {"ok": True, "supported": True, "cpu_temp_c": temperature, "active_plan": plan, "fan_control": False}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "cpu_temp_c": temperature, "message": "Confirme antes de alterar o plano de energia do Windows."}
    alias = "SCHEME_MIN" if action == "power_saver" else "SCHEME_BALANCED"
    try:
        result = subprocess.run(["powercfg", "/setactive", alias], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "message": f"Não foi possível alterar o plano de energia: {exc}"}
    if result.returncode != 0:
        return {"ok": False, "message": "O Windows recusou a mudança de plano de energia."}
    message = "Perfil de economia de energia ativado após confirmação." if action == "power_saver" else "Perfil equilibrado ativado após confirmação."
    _append_alert("thermal_profile", message, {"profile": action})
    return {"ok": True, "profile": action, "fan_control": False, "message": message}


def _emit_changes(previous: dict[str, Any], state: dict[str, Any], cooldowns: dict[str, float]) -> dict[str, Any]:
    now = time.monotonic()
    active = state["monitors"]
    if active.get("network"):
        current = _route_snapshot()
        before = previous.get("network")
        if isinstance(before, dict) and current != before and now - cooldowns.get("network", 0.0) > 60:
            _append_alert("network", "A rota ou a interface de rede mudou. Revise a conexão antes de usar dados móveis.", {"interfaces": current["interfaces"], "gateway": _mask(current["gateway"])})
            cooldowns["network"] = now
        previous["network"] = current
    if active.get("ports"):
        current = _socket_snapshot()
        before = previous.get("ports")
        if isinstance(before, dict) and current.get("available") and now - cooldowns.get("ports", 0.0) > 45:
            opened = sorted(set(current["listening"]) - set(before.get("listening", [])))
            if opened:
                _append_alert("ports", "Uma nova porta local entrou em escuta. Revise o processo associado antes de alterar regras de firewall.", {"ports": opened[:12]})
                cooldowns["ports"] = now
        previous["ports"] = current
    if active.get("processes"):
        current = _process_snapshot()
        before = previous.get("processes")
        if isinstance(before, dict) and now - cooldowns.get("processes", 0.0) > 30:
            created = [current[pid] | {"pid": pid} for pid in sorted(set(current) - set(before))]
            if created:
                _append_alert("process", "Um novo processo foi iniciado. O Rafael pode mostrar os metadados; ele não o suspendeu nem encerrou.", {"processes": created[:8]})
                cooldowns["processes"] = now
        previous["processes"] = current
    if active.get("thermal"):
        value = _temperature_snapshot()
        previous["temperature"] = value
        if value is not None and value >= 85.0 and now - cooldowns.get("thermal", 0.0) > 180:
            _append_alert("thermal", f"Alerta térmico: a CPU atingiu {value:.0f} °C. Nenhum perfil de energia foi alterado.", {"cpu_temp_c": round(value, 1)})
            cooldowns["thermal"] = now
    if active.get("clipboard"):
        digest, sensitive = _clipboard_fingerprint()
        before = previous.get("clipboard_digest")
        if digest and digest != before and sensitive and now - cooldowns.get("clipboard", 0.0) > 15:
            seconds = state["clipboard"]["clear_after_seconds"]
            _append_alert("clipboard", f"Dados possivelmente sensíveis foram copiados. O Rafael pode limpar a área de transferência em {seconds} segundos, mas aguardará sua confirmação.", {"content_logged": False})
            cooldowns["clipboard"] = now
        previous["clipboard_digest"] = digest
    if active.get("audio_jack") or active.get("microphone"):
        current = _audio_devices_snapshot()
        before = previous.get("audio_devices")
        if isinstance(before, dict) and current != before and now - cooldowns.get("audio_devices", 0.0) > 30:
            _append_alert("audio_device", "O dispositivo de áudio padrão mudou. O Rafael não alterou o volume nem abriu o microfone.", {"devices": current.get("devices", {})})
            cooldowns["audio_devices"] = now
        previous["audio_devices"] = current
    if active.get("watchdog"):
        heartbeat_path = BASE_DIR / "memory" / "sentinel_heartbeat.json"
        _atomic_write(heartbeat_path, {"at": time.time(), "pid": os.getpid(), "component": "local_sentinel"})
    if active.get("idle_automations"):
        try:
            from actions.idle_automations import run_idle_cycle
            run_idle_cycle(_append_alert)
        except Exception as exc:
            _append_alert("idle_automations", f"A automação de inatividade foi interrompida: {type(exc).__name__}.")
    return previous


def _worker_loop(stop: threading.Event) -> None:
    previous: dict[str, Any] = {}
    cooldowns: dict[str, float] = {}
    try:
        while not stop.is_set():
            state = load_state()
            if not state["enabled"]:
                break
            _sync_windows_events(state)
            previous = _emit_changes(previous, state, cooldowns)
            if stop.wait(state["interval_seconds"]):
                break
    finally:
        _WINDOW_EVENTS_STOP.set()
        _release_agent()


def _start_worker() -> dict[str, Any]:
    global _WORKER
    with _LOCK:
        if _WORKER and _WORKER.is_alive():
            return {"ok": True, "running": True, "message": "A Sentinela já está ativa neste processo."}
        if not _claim_agent():
            return {"ok": True, "running": True, "external_agent": True, "message": "A Sentinela já está ativa em outro processo local."}
        _STOP.clear()
        _WORKER = threading.Thread(target=_worker_loop, args=(_STOP,), daemon=True, name="rafael-local-sentinel")
        _WORKER.start()
    return {"ok": True, "running": True, "message": "Sentinela Local iniciada com monitores opt-in."}


def _stop_worker() -> None:
    _STOP.set()
    worker = _WORKER
    if worker and worker.is_alive() and worker is not threading.current_thread():
        worker.join(timeout=1.5)


def sentinel_status() -> dict[str, Any]:
    state = load_state()
    pid_data = _read_json(_PID_PATH, {})
    pid = int(pid_data.get("pid", 0) or 0) if isinstance(pid_data, dict) else 0
    return {
        "ok": True,
        "enabled": state["enabled"],
        "running": bool((_WORKER and _WORKER.is_alive()) or _process_alive(pid)),
        "start_with_windows": state["start_with_windows"],
        "interval_seconds": state["interval_seconds"],
        "monitors": state["monitors"],
        "audio": state["audio"],
        "clipboard_auto_clear": False,
        "supported": {
            "usb_event": platform.system() == "Windows",
            "clipboard_event": platform.system() == "Windows",
            "real_temperature": _temperature_snapshot() is not None,
        },
    }


def _set_monitors(state: dict[str, Any], names: Any, enabled: bool) -> tuple[bool, str]:
    if not isinstance(names, list) or not names:
        return False, "Informe uma lista de monitores para configurar."
    values = {str(item).strip().lower() for item in names}
    invalid = sorted(values - _MONITORS)
    if invalid:
        return False, f"Monitores inválidos: {', '.join(invalid)}."
    for name in values:
        state["monitors"][name] = enabled
    return True, ""


def sentinel_control(action: str = "status", confirmed: bool = False, monitors: Any = None,
                     interval_seconds: Any = None) -> dict[str, Any]:
    """Configure a Sentinela; ações persistentes exigem confirmação."""
    action = str(action or "status").strip().lower()
    if action == "status":
        return sentinel_status()
    state = load_state()
    if action in {"start", "stop", "enable_monitors", "disable_monitors", "set_interval"} and not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de alterar o estado persistente da Sentinela."}
    if action == "start":
        state["enabled"] = True
        if isinstance(monitors, list) and monitors:
            ok, message = _set_monitors(state, monitors, True)
            if not ok:
                return {"ok": False, "message": message}
        state = _save_state(state)
        _sync_windows_events(state)
        return _start_worker() | {"state": state}
    if action == "stop":
        state["enabled"] = False
        state = _save_state(state)
        _sync_windows_events(state)
        _stop_worker()
        return {"ok": True, "running": False, "state": state, "message": "Sentinela Local desativada; nenhum monitor fica em execução."}
    if action in {"enable_monitors", "disable_monitors"}:
        ok, message = _set_monitors(state, monitors, action == "enable_monitors")
        if not ok:
            return {"ok": False, "message": message}
        state = _save_state(state)
        _sync_windows_events(state)
        return {"ok": True, "state": state}
    if action == "set_interval":
        try:
            state["interval_seconds"] = min(_MAX_INTERVAL, max(_MIN_INTERVAL, float(interval_seconds)))
        except (TypeError, ValueError):
            return {"ok": False, "message": f"O intervalo deve ficar entre {_MIN_INTERVAL:.0f} e {_MAX_INTERVAL:.0f} segundos."}
        return {"ok": True, "state": _save_state(state)}
    if action == "alerts":
        return recent_alerts()
    if action == "clear_clipboard":
        return clear_sensitive_clipboard(confirmed)
    return {"ok": False, "message": "Ação inválida. Use status, start, stop, enable_monitors, disable_monitors, set_interval, alerts ou clear_clipboard."}


def _startup_path() -> Path | None:
    if platform.system() != "Windows":
        return None
    app_data = os.environ.get("APPDATA", "").strip()
    if not app_data:
        return None
    return Path(app_data) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "RafaelSentinela.cmd"


def sentinel_startup(action: str = "status", confirmed: bool = False) -> dict[str, Any]:
    """Instala ou remove um lançador local no Startup do usuário atual."""
    action = str(action or "status").strip().lower()
    target = _startup_path()
    if action == "status":
        return {"ok": True, "supported": target is not None, "installed": bool(target and target.exists()), "path": str(target) if target else ""}
    if action not in {"install", "remove"}:
        return {"ok": False, "message": "Ação inválida: use status, install ou remove."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de alterar a inicialização do Windows."}
    if target is None:
        return {"ok": False, "supported": False, "message": "A inicialização automática é suportada apenas no Windows."}
    if action == "remove":
        try:
            target.unlink(missing_ok=True)
        except OSError as exc:
            return {"ok": False, "message": f"Não foi possível remover a inicialização: {exc}"}
        state = load_state()
        state["start_with_windows"] = False
        return {"ok": True, "installed": False, "state": _save_state(state)}
    base = BASE_DIR
    pythonw = base / ".venv" / "Scripts" / "pythonw.exe"
    python_exe = pythonw if pythonw.exists() else Path(sys.executable)
    agent = base / "sentinel_agent.py"
    if not agent.exists():
        return {"ok": False, "message": "O agente da Sentinela não foi encontrado no projeto."}
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        content = "@echo off\r\nstart \"Rafael Sentinela\" /min \"{}\" \"{}\" --background\r\n".format(python_exe, agent)
        target.write_text(content, encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "message": f"Não foi possível criar a inicialização: {exc}"}
    state = load_state()
    state["start_with_windows"] = True
    return {"ok": True, "installed": True, "path": str(target), "state": _save_state(state), "message": "O agente iniciará com o Windows, mas os monitores continuarão desligados até uma ativação explícita."}


def run_background_agent() -> int:
    """Entry point for the Windows startup supervisor; it waits while disabled."""
    had_local_worker = False
    try:
        while not _STOP.wait(2.0):
            state = load_state()
            if not state["enabled"]:
                if had_local_worker:
                    _stop_worker()
                    had_local_worker = False
                continue
            result = _start_worker()
            # Another Rafael instance owns the active monitor. This agent stays
            # dormant and tries again after that instance releases the local lock.
            had_local_worker = bool(result.get("running") and not result.get("external_agent"))
    finally:
        _stop_worker()
        _WINDOW_EVENTS_STOP.set()
    return 0


def request_stop() -> None:
    """Allow the small launcher to stop cleanly on Windows logoff signals."""
    _STOP.set()


__all__ = [
    "audio_input_diagnostics", "clear_sensitive_clipboard", "recent_alerts", "run_background_agent",
    "network_firewall_rule", "network_snapshot", "process_guard", "sentinel_control", "sentinel_startup",
    "sentinel_status", "set_alert_callback", "thermal_profile",
]
