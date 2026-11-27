"""Automations designed for modest PCs.

All operations are local, opt-in and conservative. Destructive cleanup requires
explicit confirmation and is limited to user-provided temporary/cache paths.
"""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

import psutil

_CHANNELS: dict[str, str] = {}
_LOCK = threading.RLock()


def clipboard_channel(action: str, channel: str = "alpha", text: str = "") -> dict[str, Any]:
    key = " ".join(str(channel).lower().split())[:30]
    if not key:
        return {"ok": False, "error": "channel_empty"}
    action = str(action).lower().strip()
    with _LOCK:
        if action in {"set", "copy"}:
            if not isinstance(text, str) or len(text) > 1_000_000:
                return {"ok": False, "error": "text_invalid_or_too_large"}
            _CHANNELS[key] = text
            return {"ok": True, "channel": key, "length": len(text)}
        if action in {"get", "paste"}:
            return {"ok": True, "channel": key, "text": _CHANNELS.get(key, "")}
        if action == "clear":
            _CHANNELS.pop(key, None)
            return {"ok": True, "channel": key}
        if action == "list":
            return {"ok": True, "channels": sorted(_CHANNELS)}
    return {"ok": False, "error": "invalid_action"}


def thermal_trend(samples: int = 3, interval_seconds: float = 2.0) -> dict[str, Any]:
    samples = max(2, min(int(samples), 8))
    interval = max(0.5, min(float(interval_seconds), 10.0))
    readings: list[float] = []
    for index in range(samples):
        temperatures: list[float] = []
        try:
            for entries in psutil.sensors_temperatures(fahrenheit=False).values():
                temperatures.extend(float(e.current) for e in entries if e.current is not None)
        except (AttributeError, OSError, PermissionError, ValueError):
            temperatures = []
        if temperatures:
            readings.append(round(max(temperatures), 1))
        if index + 1 < samples:
            time.sleep(interval)
    if len(readings) < 2:
        return {"ok": True, "supported": False, "message": "temperature_sensors_unavailable"}
    delta = round(readings[-1] - readings[0], 1)
    return {
        "ok": True,
        "supported": True,
        "samples": readings,
        "start_c": readings[0],
        "end_c": readings[-1],
        "delta_c": delta,
        "trend": "rising" if delta >= 2 else "stable_or_falling",
        "note": "A tendência não diagnostica pasta térmica ou falha física; requer confirmação com carga comparável.",
    }


def dopamine_guard(scroll_events: int = 0, threshold: int = 60, confirmed: bool = False) -> dict[str, Any]:
    """Return a gentle nudge; never blocks or closes apps automatically."""
    count = max(0, int(scroll_events))
    limit = max(10, min(int(threshold), 10_000))
    triggered = count >= limit
    return {
        "ok": True,
        "triggered": triggered,
        "message": "Faça uma pausa e revise seu objetivo atual." if triggered else "below_threshold",
        "enforcement": "advisory_only",
        "confirmed": bool(confirmed),
    }


def inspect_cleanup(paths: list[str] | None = None, older_days: int = 30, limit: int = 100) -> dict[str, Any]:
    """Dry-run scan of explicit directories; never deletes in this action."""
    roots = [Path(p).expanduser() for p in (paths or []) if str(p).strip()]
    days = max(1, min(int(older_days), 3650))
    cutoff = time.time() - days * 86400
    candidates: list[dict[str, Any]] = []
    for root in roots[:10]:
        if not root.is_dir() or root.is_symlink():
            continue
        try:
            for item in root.rglob("*"):
                if len(candidates) >= max(1, min(int(limit), 1000)):
                    break
                if item.is_symlink() or not item.is_file():
                    continue
                try:
                    stat = item.stat()
                except OSError:
                    continue
                if stat.st_mtime < cutoff:
                    candidates.append({"path": str(item), "size": stat.st_size})
        except OSError:
            continue
    return {"ok": True, "dry_run": True, "older_days": days, "candidates": candidates, "total": len(candidates)}


def cleanup_confirmed(paths: list[str] | None = None, older_days: int = 30, confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "error": "explicit_confirmation_required", "dry_run": True}
    report = inspect_cleanup(paths, older_days, limit=1000)
    removed = 0
    skipped = 0
    for entry in report["candidates"]:
        path = Path(entry["path"])
        try:
            path.unlink()
            removed += 1
        except OSError:
            skipped += 1
    return {"ok": True, "removed": removed, "skipped": skipped, "warning": "Only explicit user-provided paths were processed."}


def safe_orphan_scan(paths: list[str] | None = None, limit: int = 100) -> dict[str, Any]:
    """List possible leftovers only; it never assumes a folder is orphaned."""
    result = inspect_cleanup(paths, older_days=365, limit=limit)
    result["classification"] = "review_required"
    result["message"] = "A pasta não foi considerada órfã automaticamente; revise antes de remover."
    return result


__all__ = ["clipboard_channel", "thermal_trend", "dopamine_guard", "inspect_cleanup", "cleanup_confirmed", "safe_orphan_scan"]
