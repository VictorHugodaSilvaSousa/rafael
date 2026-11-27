"""Lightweight proactive skill loader.

The loader is intentionally opt-in: once started, it keeps a tiny background
loop alive and wakes Rafael's existing skill/event runtime. It does not create
new AI/audio workers and never executes arbitrary plugin code.

On Windows, pywin32 is used only when available to read recent Event Viewer
records. On every platform, schedule is used for bounded periodic checks.
"""
from __future__ import annotations

import os
import platform
import threading
import time
from typing import Any, Callable

import psutil

try:
    import schedule  # type: ignore
except Exception:  # optional dependency; feature reports unavailable
    schedule = None

try:
    import win32evtlog  # type: ignore
except Exception:  # optional Windows dependency
    win32evtlog = None

_LOCK = threading.RLock()
_STOP = threading.Event()
_WORKER: threading.Thread | None = None
_WAKE_CALLBACK: Callable[[dict[str, Any]], None] | None = None
_STATE: dict[str, Any] = {
    "last_event_record": {"Security": 0, "System": 0},
    "resource_streak": 0,
    "last_resource_alert": 0.0,
    "last_security_alert": 0.0,
    "usb_drives": set(),
    "last_usb_event": 0.0,
}

DEFAULTS = {
    "interval_seconds": 30.0,
    "cpu": 85.0,
    "memory": 85.0,
    "disk": 90.0,
    "resource_streak": 2,
    "security_cooldown": 120.0,
}


def set_wake_callback(callback: Callable[[dict[str, Any]], None] | None) -> None:
    """Optional bridge for the UI/core notification layer."""
    global _WAKE_CALLBACK
    _WAKE_CALLBACK = callback


def _wake(event: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Wake the existing event/skill runtime; no new AI worker is created."""
    data = dict(payload)
    data.setdefault("source", "plugin_loader")
    try:
        from actions.skill_registry import dispatch_event
        result = dispatch_event(event, data)
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
    if _WAKE_CALLBACK:
        try:
            _WAKE_CALLBACK({"event": event, **data, "dispatch": result})
        except Exception:
            pass
    return result


def _windows_event_poll() -> list[dict[str, Any]]:
    """Read only a small newest slice of Windows Event Log."""
    if platform.system() != "Windows" or win32evtlog is None:
        return []
    records: list[dict[str, Any]] = []
    handles = []
    try:
        for log_name in ("Security", "System"):
            try:
                handle = win32evtlog.OpenEventLog(None, log_name)
                handles.append(handle)
                flags = win32evtlog.EVENTLOG_BACKWARDS_READ | win32evtlog.EVENTLOG_SEQUENTIAL_READ
                events = win32evtlog.ReadEventLog(handle, flags, 0) or []
            except Exception:
                continue
            for ev in events[:40]:
                record_id = int(getattr(ev, "RecordNumber", 0) or 0)
                event_id = int(getattr(ev, "EventID", 0) or 0) & 0xFFFF
                last_seen = int((_STATE.get("last_event_record") or {}).get(log_name, 0))
                if record_id <= last_seen:
                    continue
                records.append({
                    "log": log_name,
                    "record_id": record_id,
                    "event_id": event_id,
                    "source": str(getattr(ev, "SourceName", "")),
                    "time": str(getattr(ev, "TimeGenerated", "")),
                    "strings": [str(x) for x in (getattr(ev, "StringInserts", None) or [])[:12]],
                })
    finally:
        for handle in handles:
            try:
                win32evtlog.CloseEventLog(handle)
            except Exception:
                pass
    if records:
        last = dict(_STATE.get("last_event_record") or {})
        for item in records:
            last[item["log"]] = max(int(last.get(item["log"], 0)), int(item["record_id"]))
        _STATE["last_event_record"] = last
    return records


def _check_windows_logs(config: dict[str, Any]) -> None:
    security_ids = {4625, 4648, 1102}
    system_ids = {41, 6008, 7045, 7031, 7034}
    cooldown = max(30.0, float(config.get("security_cooldown", DEFAULTS["security_cooldown"])))
    now = time.monotonic()
    for event in _windows_event_poll():
        ids = security_ids if event["log"] == "Security" else system_ids
        if event["event_id"] not in ids:
            continue
        if now - float(_STATE.get("last_security_alert", 0.0)) < cooldown:
            continue
        _STATE["last_security_alert"] = now
        kind = "securityEvent"
        message = f"Windows {event['log']} Event ID {event['event_id']} (registro {event['record_id']})"
        payload = {"message": message, "event_id": event["event_id"], "log": event["log"], "record": event}
        _wake(kind, payload)
        if event["log"] == "System" and event["event_id"] in system_ids:
            _wake("systemHealth", payload)


def _check_resources(config: dict[str, Any]) -> None:
    cpu = float(psutil.cpu_percent(interval=None))
    memory = float(psutil.virtual_memory().percent)
    disk_path = os.environ.get("SystemDrive", "C:") if platform.system() == "Windows" else "/"
    try:
        disk = float(psutil.disk_usage(disk_path).percent)
    except Exception:
        disk = 0.0
    over = (
        cpu >= float(config.get("cpu", DEFAULTS["cpu"]))
        or memory >= float(config.get("memory", DEFAULTS["memory"]))
        or disk >= float(config.get("disk", DEFAULTS["disk"]))
    )
    if over:
        _STATE["resource_streak"] = int(_STATE.get("resource_streak", 0)) + 1
    else:
        _STATE["resource_streak"] = 0
    required = max(1, int(config.get("resource_streak", DEFAULTS["resource_streak"])))
    if not over or _STATE["resource_streak"] < required:
        return
    now = time.monotonic()
    if now - float(_STATE.get("last_resource_alert", 0.0)) < 60.0:
        return
    _STATE["last_resource_alert"] = now
    _wake("resourceAnomaly", {
        "message": "Limite de recurso excedido de forma sustentada.",
        "cpu": round(cpu, 1), "memory": round(memory, 1), "disk": round(disk, 1),
    })




def _check_usb_events(config: dict[str, Any]) -> None:
    if platform.system() != "Windows":
        return
    try:
        from actions.usb_event_security import removable_drives
        current = set(removable_drives())
        previous = set(_STATE.get("usb_drives") or set())
        inserted = sorted(current - previous)
        removed = sorted(previous - current)
        _STATE["usb_drives"] = current
        now = time.monotonic()
        if inserted and now - float(_STATE.get("last_usb_event", 0.0)) >= 2.0:
            _STATE["last_usb_event"] = now
            for drive in inserted[:8]:
                _wake("usbInserted", {
                    "message": f"Unidade removível inserida: {drive}",
                    "drive": drive,
                    "security_scan_available": True,
                    "removed_drives": removed,
                })
    except Exception:
        pass

def _worker(interval: float, config: dict[str, Any]) -> None:
    if schedule is None:
        return
    schedule.clear("rafael-proactive")
    schedule.every(max(5.0, interval)).seconds.do(_check_resources, config).tag("rafael-proactive")
    if platform.system() == "Windows" and win32evtlog is not None:
        schedule.every(max(10.0, interval)).seconds.do(_check_windows_logs, config).tag("rafael-proactive")
    if platform.system() == "Windows":
        schedule.every(max(2.0, min(interval, 5.0))).seconds.do(_check_usb_events, config).tag("rafael-proactive")
    while not _STOP.wait(1.0):
        try:
            schedule.run_pending()
        except Exception:
            # A monitor failure must never take down Rafael's main loop.
            pass
    schedule.clear("rafael-proactive")


def control(action: str = "status", confirmed: bool = False,
            interval_seconds: float = 30.0, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    """status/start/stop for the proactive loader. Start is explicitly confirmed."""
    global _WORKER
    action = str(action or "status").strip().lower()
    with _LOCK:
        running = bool(_WORKER and _WORKER.is_alive())
        if action == "status":
            return {
                "ok": True, "running": running,
                "schedule_available": schedule is not None,
                "windows_event_log_available": win32evtlog is not None and platform.system() == "Windows",
                "interval_seconds": max(5.0, min(float(interval_seconds), 300.0)),
                "usb_event_monitor": platform.system() == "Windows",
            }
        if action == "stop":
            _STOP.set()
            worker = _WORKER
            _WORKER = None
            if worker and worker.is_alive() and worker is not threading.current_thread():
                worker.join(timeout=1.5)
            return {"ok": True, "running": False}
        if action != "start":
            return {"ok": False, "error": "Use status, start ou stop."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ativar o monitoramento proativo."}
        if schedule is None:
            return {"ok": False, "error": "A biblioteca schedule não está instalada."}
        if running:
            return {"ok": True, "running": True, "message": "Monitor proativo já está ativo."}
        try:
            interval = max(5.0, min(float(interval_seconds), 300.0))
        except (TypeError, ValueError):
            return {"ok": False, "error": "interval_seconds inválido."}
        clean = dict(DEFAULTS)
        clean["interval_seconds"] = interval
        for key in ("cpu", "memory", "disk", "resource_streak", "security_cooldown"):
            if thresholds and key in thresholds:
                clean[key] = thresholds[key]
        _STOP.clear()
        _WORKER = threading.Thread(target=_worker, args=(interval, clean), daemon=True, name="rafael-plugin-loader")
        _WORKER.start()
        return {"ok": True, "running": True, "interval_seconds": interval,
                "windows_event_log": bool(platform.system() == "Windows" and win32evtlog is not None)}
