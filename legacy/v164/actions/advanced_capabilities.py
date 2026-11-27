"""Advanced, optional and lightweight capabilities for Rafael.

The module keeps hardware/network/browser integrations opt-in and lazy.
Destructive or externally visible operations require explicit confirmation.
No arbitrary shell commands are accepted from skill definitions.
"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None

try:
    import schedule  # type: ignore
except Exception:  # pragma: no cover
    schedule = None

try:
    import serial  # type: ignore
    import serial.tools.list_ports as _list_ports  # type: ignore
except Exception:  # pragma: no cover
    serial = None
    _list_ports = None

BASE_DIR = Path(__file__).resolve().parent.parent
STATE_DIR = BASE_DIR / "memory"
SCHEDULE_FILE = STATE_DIR / "scheduled_jobs.json"
ALLOWED_SCRIPT_ROOT = (STATE_DIR / "scheduled_scripts").resolve()
ALLOWED_MANAGERS = {"pip", "npm"}
_PORT_LOCK = threading.RLock()
_PORTS: dict[str, Any] = {}
_SCHEDULE_LOCK = threading.RLock()
_SCHEDULE_STOP = threading.Event()
_SCHEDULE_THREAD: threading.Thread | None = None
_SCHEDULE_JOBS: dict[str, dict[str, Any]] = {}


def _clean_text(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _require_confirmation(confirmed: bool, message: str) -> dict[str, Any] | None:
    if confirmed:
        return None
    return {"ok": False, "requires_confirmation": True, "message": message}


def _load_jobs() -> dict[str, dict[str, Any]]:
    global _SCHEDULE_JOBS
    try:
        data = json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))
        jobs = data if isinstance(data, dict) else {}
    except Exception:
        jobs = {}
    _SCHEDULE_JOBS = {str(k): v for k, v in jobs.items() if isinstance(v, dict)}
    return _SCHEDULE_JOBS


def _save_jobs() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SCHEDULE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(_SCHEDULE_JOBS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(SCHEDULE_FILE)


def _resolve_script(path: str) -> Path | None:
    raw = Path(path).expanduser()
    try:
        candidate = raw.resolve()
    except OSError:
        return None
    roots = [BASE_DIR.resolve(), ALLOWED_SCRIPT_ROOT]
    for root in roots:
        try:
            candidate.relative_to(root)
            return candidate if candidate.is_file() else None
        except ValueError:
            continue
    return None


def _run_safe_script(path: Path, timeout: int = 120) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".py":
        argv = [sys.executable, str(path)]
    elif suffix == ".bat" and platform.system() == "Windows":
        argv = ["cmd", "/d", "/c", str(path)]
    elif suffix == ".ps1" and platform.system() == "Windows":
        argv = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)]
    else:
        return {"ok": False, "error": "Apenas scripts .py, .bat (Windows) e .ps1 (Windows) são permitidos."}
    try:
        proc = subprocess.run(argv, cwd=str(path.parent), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=max(5, min(timeout, 600)))
        return {"ok": proc.returncode == 0, "returncode": proc.returncode,
                "stdout": proc.stdout[-3000:], "stderr": proc.stderr[-3000:]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _schedule_tick() -> None:
    if schedule is None:
        return
    schedule.run_pending()


def _start_scheduler_thread() -> None:
    global _SCHEDULE_THREAD
    if schedule is None:
        return
    with _SCHEDULE_LOCK:
        if _SCHEDULE_THREAD and _SCHEDULE_THREAD.is_alive():
            return
        _SCHEDULE_STOP.clear()
        _load_jobs()
        for stored in list(_SCHEDULE_JOBS.values()):
            try:
                schedule.clear(f"rafael-job-{stored['id']}")
                _build_schedule_job(stored)
            except Exception:
                continue

        def worker() -> None:
            while not _SCHEDULE_STOP.wait(1.0):
                try:
                    _schedule_tick()
                except Exception:
                    pass

        _SCHEDULE_THREAD = threading.Thread(target=worker, daemon=True, name="rafael-advanced-scheduler")
        _SCHEDULE_THREAD.start()


def _register_job(job: dict[str, Any]) -> None:
    _load_jobs()
    _SCHEDULE_JOBS[str(job["id"])] = job
    _save_jobs()


def _build_schedule_job(job: dict[str, Any]) -> bool:
    if schedule is None:
        return False
    job_id = str(job["id"])
    script = Path(str(job["script"]))
    def callback() -> None:
        result = _run_safe_script(script, int(job.get("timeout", 120)))
        job["last_run"] = int(time.time())
        job["last_result"] = {"ok": result.get("ok"), "returncode": result.get("returncode")}
        try:
            _save_jobs()
        except Exception:
            pass

    kind = str(job.get("kind", "daily"))
    when = str(job.get("time", "03:00"))
    if kind == "every_minutes":
        schedule.every(max(1, int(job.get("minutes", 60)))).minutes.do(callback).tag(f"rafael-job-{job_id}")
    elif kind == "hourly":
        schedule.every().hour.at(f":{str(job.get('minute', 0)).zfill(2)}").do(callback).tag(f"rafael-job-{job_id}")
    else:
        schedule.every().day.at(when).do(callback).tag(f"rafael-job-{job_id}")
    return True


def scheduler_control(action: str, **kwargs: Any) -> dict[str, Any]:
    action = _clean_text(action, 40).lower() or "status"
    if schedule is None:
        return {"ok": False, "available": False, "message": "A biblioteca schedule não está instalada."}
    if action == "status":
        jobs = _load_jobs()
        return {"ok": True, "running": bool(_SCHEDULE_THREAD and _SCHEDULE_THREAD.is_alive()), "jobs": list(jobs.values())}
    if action == "stop":
        _SCHEDULE_STOP.set()
        for job_id in list(_load_jobs().keys()):
            schedule.clear(f"rafael-job-{job_id}")
        return {"ok": True, "running": False}
    if action == "list":
        return {"ok": True, "jobs": list(_load_jobs().values())}
    if action == "cancel":
        job_id = _clean_text(kwargs.get("job_id"), 80)
        jobs = _load_jobs()
        if job_id not in jobs:
            return {"ok": False, "message": "Agendamento não encontrado."}
        schedule.clear(f"rafael-job-{job_id}")
        jobs.pop(job_id, None)
        _save_jobs()
        return {"ok": True, "cancelled": job_id}
    if action == "schedule_script":
        confirmed = bool(kwargs.get("confirmed", False))
        blocked = _require_confirmation(confirmed, "Agendar um script requer confirmação explícita.")
        if blocked:
            return blocked
        script = _resolve_script(str(kwargs.get("script", "")))
        if not script:
            return {"ok": False, "message": "O script precisa estar dentro do projeto do Rafael ou de memory/scheduled_scripts."}
        job_id = str(kwargs.get("job_id") or uuid.uuid4().hex[:10])
        job = {
            "id": job_id,
            "script": str(script),
            "kind": _clean_text(kwargs.get("kind", "daily"), 20),
            "time": _clean_text(kwargs.get("time", "03:00"), 8),
            "minutes": int(kwargs.get("minutes", 60) or 60),
            "minute": int(kwargs.get("minute", 0) or 0),
            "timeout": int(kwargs.get("timeout", 120) or 120),
            "created_at": int(time.time()),
            "last_run": None,
            "last_result": None,
        }
        if not _build_schedule_job(job):
            return {"ok": False, "message": "Não foi possível registrar o agendamento."}
        _register_job(job)
        _start_scheduler_thread()
        return {"ok": True, "job": job}
    return {"ok": False, "message": "Ação de agendamento inválida."}


def serial_gateway(action: str = "status", port: str = "", baudrate: int = 9600,
                   data: str = "", timeout: float = 1.0, confirmed: bool = False) -> dict[str, Any]:
    action = _clean_text(action, 30).lower()
    if serial is None or _list_ports is None:
        return {"ok": False, "available": False, "message": "pyserial não instalado. A ponte serial permanece opcional."}
    if action in {"connect", "disconnect", "write"}:
        blocked = _require_confirmation(confirmed, "Acesso a uma porta serial exige confirmação explícita.")
        if blocked:
            return blocked
    if action == "list":
        ports = [{"device": p.device, "description": p.description, "hwid": p.hwid} for p in _list_ports.comports()]
        return {"ok": True, "ports": ports}
    key = _clean_text(port, 40)
    if action == "connect":
        try:
            conn = serial.Serial(key, int(baudrate), timeout=max(0.1, min(float(timeout), 10.0)))
            with _PORT_LOCK:
                _PORTS[key] = conn
            return {"ok": True, "connected": True, "port": key, "baudrate": int(baudrate)}
        except Exception as exc:
            return {"ok": False, "connected": False, "error": str(exc)}
    if action == "disconnect":
        with _PORT_LOCK:
            conn = _PORTS.pop(key, None)
        if conn is None:
            return {"ok": True, "connected": False, "port": key}
        try:
            conn.close()
        except Exception:
            pass
        return {"ok": True, "connected": False, "port": key}
    if action in {"status", "health"}:
        with _PORT_LOCK:
            conn = _PORTS.get(key) if key else None
        return {"ok": True, "available": True, "port": key or None,
                "connected": bool(conn and getattr(conn, "is_open", False)),
                "ports": [p.device for p in _list_ports.comports()]}
    with _PORT_LOCK:
        conn = _PORTS.get(key)
    if conn is None or not getattr(conn, "is_open", False):
        return {"ok": False, "message": "A porta não está conectada."}
    if action == "write":
        payload = str(data).encode("utf-8")[:4096]
        try:
            conn.write(payload)
            return {"ok": True, "written": len(payload), "port": key}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    if action == "read":
        try:
            raw = conn.read_all()[:8192]
            return {"ok": True, "data": raw.decode("utf-8", "replace"), "bytes": len(raw), "port": key}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    return {"ok": False, "message": "Ação serial inválida."}


def iot_physical_trigger(port: str, command: str, baudrate: int = 9600, confirmed: bool = False) -> dict[str, Any]:
    blocked = _require_confirmation(confirmed, "Acionar relé, luz, motor ou outra saída física requer confirmação explícita.")
    if blocked:
        return blocked
    # Connect if needed, then send only the user-provided command.
    state = serial_gateway("status", port=port, baudrate=baudrate)
    if not state.get("connected"):
        state = serial_gateway("connect", port=port, baudrate=baudrate, confirmed=True)
        if not state.get("ok"):
            return state
    return serial_gateway("write", port=port, baudrate=baudrate, data=command, confirmed=True)


def peripheral_health_ping(ports: list[str] | None = None, camera_indices: list[int] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"ok": True, "serial": [], "cameras": []}
    if serial is not None and _list_ports is not None:
        wanted = set(ports or [])
        for p in _list_ports.comports():
            if wanted and p.device not in wanted:
                continue
            with _PORT_LOCK:
                conn = _PORTS.get(p.device)
            result["serial"].append({"port": p.device, "description": p.description,
                                     "connected": bool(conn and getattr(conn, "is_open", False))})
    if camera_indices is not None:
        try:
            import cv2
            for index in camera_indices[:8]:
                cap = cv2.VideoCapture(int(index), cv2.CAP_DSHOW if platform.system() == "Windows" else 0)
                ok, _ = cap.read()
                cap.release()
                result["cameras"].append({"index": int(index), "responding": bool(ok)})
        except Exception as exc:
            result["cameras_error"] = str(exc)
    return result


def web_bridge_navigator(args: dict[str, Any]) -> dict[str, Any]:
    """Reuse the existing guarded browser controller without importing it at startup."""
    try:
        from actions.browser_control import browser_control
        params = dict(args)
        params["action"] = str(params.get("browser_action") or params.get("nav_action") or "go_to").strip()
        return {"ok": True, "result": browser_control(params)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def semantic_memory_vault(action: str = "search", query: str = "", limit: int = 10, path: str = "", confirmed: bool = False) -> dict[str, Any]:
    from actions.knowledge_vault import knowledge_vault
    return knowledge_vault({"action": action, "query": query, "limit": limit, "path": path, "confirmed": confirmed})


def offline_agent_status() -> dict[str, Any]:
    try:
        from core.llm_client import _ollama_available  # type: ignore
        available = bool(_ollama_available())
    except Exception:
        available = False
    return {"ok": True, "local_text_backend_available": available,
            "internet_required": not available, "audio_changed": False, "microphone_changed": False}


def dependency_shield_scanner(project_dir: str = ".", manager: str = "", confirmed: bool = False) -> dict[str, Any]:
    blocked = _require_confirmation(confirmed, "Executar uma auditoria de dependências requer confirmação explícita.")
    if blocked:
        return blocked
    project = Path(project_dir).expanduser().resolve()
    if manager and manager not in ALLOWED_MANAGERS:
        return {"ok": False, "message": "Gerenciador não permitido. Use pip ou npm."}
    if (project / "requirements.txt").exists() and (not manager or manager == "pip") and shutil.which("pip-audit"):
        proc = subprocess.run(["pip-audit", "-r", str(project / "requirements.txt")], cwd=str(project), capture_output=True, text=True, timeout=60)
        return {"ok": proc.returncode == 0, "manager": "pip", "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:]}
    if (project / "package-lock.json").exists() and (not manager or manager == "npm") and shutil.which("npm"):
        proc = subprocess.run(["npm", "audit", "--audit-level=high"], cwd=str(project), capture_output=True, text=True, timeout=60)
        return {"ok": proc.returncode == 0, "manager": "npm", "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:]}
    return {"ok": True, "status": "manifest/auditor não disponível; nenhuma instalação foi feita."}


def thermal_governor(action: str = "status", threshold_c: float = 85.0, confirmed: bool = False) -> dict[str, Any]:
    action = _clean_text(action, 30).lower()
    if action != "status":
        blocked = _require_confirmation(confirmed, "Alterar prioridade de tarefas por temperatura requer confirmação explícita.")
        if blocked:
            return blocked
    temps: dict[str, float] = {}
    if psutil and hasattr(psutil, "sensors_temperatures"):
        try:
            for name, entries in (psutil.sensors_temperatures() or {}).items():
                for entry in entries:
                    current = getattr(entry, "current", None)
                    if current is not None:
                        temps[f"{name}:{getattr(entry, 'label', '')}".strip(":")] = float(current)
        except Exception:
            pass
    hottest = max(temps.values()) if temps else None
    return {"ok": True, "supported": bool(temps), "temperatures_c": temps,
            "hottest_c": hottest, "threshold_c": float(threshold_c),
            "thermal_alert": bool(hottest is not None and hottest >= float(threshold_c)),
            "action": "pause_optional_ai_work" if action != "status" and hottest and hottest >= float(threshold_c) else "observe_only"}


def waitable_timer_wakeup(when_epoch: float, confirmed: bool = False) -> dict[str, Any]:
    blocked = _require_confirmation(confirmed, "Programar um evento de despertar do Windows requer confirmação explícita.")
    if blocked:
        return blocked
    if platform.system() != "Windows":
        return {"ok": False, "supported": False, "message": "O timer de despertar usa a API Win32 e só está disponível no Windows."}
    delay = max(0.0, float(when_epoch) - time.time())
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateWaitableTimerW(None, True, None)
        if not handle:
            return {"ok": False, "error": "CreateWaitableTimerW falhou."}
        # Relative due time in 100ns units; negative value means relative.
        due = ctypes.c_longlong(-int(delay * 10_000_000))
        ok = kernel32.SetWaitableTimer(handle, ctypes.byref(due), 0, None, None, True)
        if not ok:
            kernel32.CloseHandle(handle)
            return {"ok": False, "error": "SetWaitableTimer falhou."}
        return {"ok": True, "scheduled": True, "delay_seconds": round(delay, 1), "handle_created": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def unauthorized_login_sentinel(event_id: int = 4625, failures: int = 1, confirmed: bool = False) -> dict[str, Any]:
    suspicious = int(event_id) == 4625 and int(failures) > 0
    return {"ok": True, "event_id": int(event_id), "failures": int(failures), "suspicious": suspicious,
            "action": "alert_and_prepare_diagnostic" if suspicious else "observe", "network_block_requires_confirmation": True,
            "webcam_snapshot_requires_confirmation": True}


def process_failure_agent(process_name: str = "", error: str = "") -> dict[str, Any]:
    return {"ok": True, "process": _clean_text(process_name, 120),
            "diagnostic_prompt": f"Diagnostique a falha do processo {_clean_text(process_name,120)}. Erro: {_clean_text(error,1500)}",
            "automatic_restart": False}


def bluetooth_proximity_lock(address: str = "", action: str = "status", confirmed: bool = False) -> dict[str, Any]:
    from actions.security_sentinel import proximity_check, auto_lock_check
    action = _clean_text(action, 30).lower()
    if action == "status":
        return proximity_check(address)
    blocked = _require_confirmation(confirmed, "Ações de bloqueio por proximidade exigem confirmação explícita.")
    if blocked:
        return blocked
    return auto_lock_check(address, confirmed=True)


def wifi_adapter_health() -> dict[str, Any]:
    from actions.wifi_sensing import status
    data = status()
    if not isinstance(data, dict):
        return {"ok": True, "wifi": data}
    # Optional low-cost latency probe only to the configured default gateway.
    gateway = None
    if platform.system() == "Windows":
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1).NextHop"], capture_output=True, text=True, timeout=6).stdout.strip()
            gateway = out or None
        except Exception:
            pass
    if gateway and shutil.which("ping"):
        try:
            args = ["ping", "-n", "1", "-w", "1000", gateway] if platform.system() == "Windows" else ["ping", "-c", "1", "-W", "1", gateway]
            proc = subprocess.run(args, capture_output=True, text=True, timeout=4)
            data["gateway"] = gateway
            data["gateway_reachable"] = proc.returncode == 0
        except Exception:
            pass
    return data


def gui_context_extractor(image_path: str = "") -> dict[str, Any]:
    if not image_path or not Path(image_path).is_file():
        return {"ok": False, "message": "Informe a imagem/captura da janela."}
    try:
        import pytesseract  # type: ignore
        from PIL import Image
        text = pytesseract.image_to_string(Image.open(image_path))
        return {"ok": True, "engine": "tesseract", "text": text[:8000]}
    except Exception as exc:
        return {"ok": False, "message": "OCR opcional não disponível.", "detail": str(exc)}


def local_email_digest(max_items: int = 10) -> dict[str, Any]:
    from actions.email_digest import unread_email_subjects
    return unread_email_subjects(max_items=max_items)


def advanced_operation(action: str, **kwargs: Any) -> dict[str, Any]:
    action = _clean_text(action, 60).lower()
    routes = {
        "serial": lambda: serial_gateway(**kwargs),
        "iot_trigger": lambda: iot_physical_trigger(**kwargs),
        "peripheral_health": lambda: peripheral_health_ping(**kwargs),
        "web_navigator": lambda: web_bridge_navigator(kwargs),
        "schedule": lambda: scheduler_control(**kwargs),
        "swarm": lambda: {"ok": True, "mode": "planner", "specialists": list(kwargs.get("specialists") or []), "task": _clean_text(kwargs.get("task"), 1000), "note": "Orquestração leve; cada especialista executa sua própria ferramenta quando solicitado."},
        "memory": lambda: semantic_memory_vault(**kwargs),
        "offline": offline_agent_status,
        "dependency_shield": lambda: dependency_shield_scanner(**kwargs),
        "thermal": lambda: thermal_governor(**kwargs),
        "waitable_timer": lambda: waitable_timer_wakeup(**kwargs),
        "login_sentinel": lambda: unauthorized_login_sentinel(**kwargs),
        "process_failure": lambda: process_failure_agent(**kwargs),
        "bluetooth_proximity": lambda: bluetooth_proximity_lock(**kwargs),
        "wifi_health": wifi_adapter_health,
        "gui_ocr": lambda: gui_context_extractor(**kwargs),
        "email_digest": lambda: local_email_digest(int(kwargs.get("max_items", 10) or 10)),
    }
    fn = routes.get(action)
    if fn is None:
        return {"ok": False, "message": "Ação avançada desconhecida."}
    try:
        return fn()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


__all__ = [
    "advanced_operation", "serial_gateway", "iot_physical_trigger", "peripheral_health_ping",
    "web_bridge_navigator", "scheduler_control", "dependency_shield_scanner", "thermal_governor",
    "waitable_timer_wakeup", "unauthorized_login_sentinel", "process_failure_agent",
    "bluetooth_proximity_lock", "wifi_adapter_health", "gui_context_extractor", "local_email_digest",
    "semantic_memory_vault", "offline_agent_status",
]
