"""Low-overhead in-process timers for short voice reminders and skills."""
from __future__ import annotations

import threading
import time
import uuid

_MAX_TIMERS = 16
_LOCK = threading.Lock()
_TIMERS: dict[str, threading.Event] = {}


def schedule_timer(seconds: int, label: str, callback) -> dict:
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Duração inválida."}
    if seconds < 1 or seconds > 86400:
        return {"ok": False, "error": "O timer deve ficar entre 1 segundo e 24 horas."}
    label = " ".join(str(label or "Lembrete").split())[:80] or "Lembrete"
    with _LOCK:
        if len(_TIMERS) >= _MAX_TIMERS:
            return {"ok": False, "error": "Limite de timers ativos atingido."}
        timer_id = uuid.uuid4().hex[:10]
        cancel = threading.Event()
        _TIMERS[timer_id] = cancel

    def worker() -> None:
        try:
            if cancel.wait(seconds):
                return
            try:
                callback(label)
            except Exception:
                pass
        finally:
            with _LOCK:
                _TIMERS.pop(timer_id, None)

    threading.Thread(target=worker, name=f"rafael-timer-{timer_id}", daemon=True).start()
    return {"ok": True, "timer_id": timer_id, "seconds": seconds, "label": label}


def cancel_timer(timer_id: str) -> dict:
    timer_id = str(timer_id or "").strip()
    with _LOCK:
        event = _TIMERS.get(timer_id)
    if event is None:
        return {"ok": False, "error": "Timer não encontrado."}
    event.set()
    return {"ok": True, "cancelled": timer_id}


def list_timers() -> dict:
    with _LOCK:
        ids = list(_TIMERS)
    return {"ok": True, "timers": ids}
