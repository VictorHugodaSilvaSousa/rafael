"""Runtime visual tuning for low-resource Rafael sessions.

This module is intentionally independent from PortAudio, asyncio, Qt and the
Gemini session. It only classifies an already-collected CPU/RAM snapshot and
returns conservative visual recommendations. The audio buffer, callback,
latency and PCM chunk sizes are never changed here.
"""
from __future__ import annotations

from typing import Any


_LEVELS = {"normal", "degraded", "critical"}


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, result)


def assess_resources(
    cpu_percent: Any,
    memory_percent: Any,
    *,
    speaking: bool = False,
) -> dict[str, Any]:
    """Return a bounded visual policy for one local resource snapshot.

    The thresholds are deliberately conservative. ``degraded`` slows optional
    camera/UI work, while ``critical`` slows it further. During speech the
    policy is marked as deferred: callers must not reconfigure visual timers
    until playback has finished. No policy ever pauses audio or changes its
    buffer.
    """
    cpu = min(100.0, _number(cpu_percent))
    memory = min(100.0, _number(memory_percent))

    if cpu >= 95.0 or memory >= 90.0:
        level = "critical"
        reason = "uso crítico de CPU ou memória"
        visual_factor = 3
    elif cpu >= 85.0 or memory >= 80.0:
        level = "degraded"
        reason = "uso elevado de CPU ou memória"
        visual_factor = 2
    else:
        level = "normal"
        reason = "recursos dentro do limite"
        visual_factor = 1

    return {
        "level": level,
        "cpu_percent": round(cpu, 1),
        "memory_percent": round(memory, 1),
        "visual_factor": visual_factor,
        "defer_until_speech_ends": bool(speaking),
        "throttle_camera": level != "normal",
        "pause_hud": level == "critical",
        "reason": reason,
        "audio_policy": "preservar pipeline PCM integralmente",
    }


def policy_intervals(
    policy: dict[str, Any],
    *,
    animation_ms: int,
    metric_ms: int,
    camera_s: float,
    face_s: float,
) -> dict[str, Any]:
    """Scale only optional visual intervals and clamp them to safe bounds."""
    level = str((policy or {}).get("level", "normal")).strip().lower()
    factor = 1 if level not in _LEVELS else int((policy or {}).get("visual_factor", 1) or 1)
    factor = max(1, min(factor, 3))

    return {
        "animation_ms": max(100, min(int(animation_ms) * factor, 2000)),
        "metric_ms": max(8000, min(int(metric_ms) * factor, 120000)),
        "camera_s": max(0.08, min(float(camera_s) * factor, 2.0)),
        "face_s": max(0.33, min(float(face_s) * factor, 10.0)),
        "level": level if level in _LEVELS else "normal",
    }


def hardware_guardian(player: Any = None, threshold_c: float = 85.0) -> dict[str, Any]:
    """Sample host resources and enter low-power mode when critical.

    Thermal support is best-effort; CPU/RAM pressure is also considered so the
    Rafael can protect responsiveness even on hardware where temperature
    sensors are unavailable.
    """
    from core.resource_governor import sample, enter_low_power
    snap = sample(threshold_c)
    if snap.get("critical"):
        reason = f"proteção automática: CPU {snap.get('cpu_percent')}%, RAM {snap.get('memory_percent')}%, temperatura {snap.get('hottest_c')}°C"
        low = enter_low_power(reason, player=player)
        return {"ok": bool(low.get("ok", True)), "protected": True, "sample": snap, "transition": low}
    return {"ok": True, "protected": False, "sample": snap}
