"""Detecção conservadora de perfil para adaptação local do Rafael.

O módulo não instala pacotes, não altera clocks, não libera memória e não grava
configuração automaticamente. Ele coleta uma fotografia curta dos recursos locais
e devolve limites de execução para a sessão atual.
"""
from __future__ import annotations

import os
import platform
from typing import Any


_PROFILE_ALIASES = {
    "a": "auto",
    "automatic": "auto",
    "automatico": "auto",
    "automático": "auto",
    "auto_detect": "auto",
    "autodetect": "auto",
    "ultra-lite": "ultra_lite",
    "ultralite": "ultra_lite",
    "balanced": "balanced",
    "high": "balanced",
    "f": "full",
    "vision": "full",
}

_WORKER_NAMES = (
    "dashboard",
    "resource_monitor",
    "light_automations",
    "topic_monitor",
    "proactive",
)


def _normalise_profile(value: Any) -> str:
    raw = str(value or "auto").strip().lower()
    return _PROFILE_ALIASES.get(raw, raw or "auto")


def _safe_number(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number >= 0 else default


def detect_hardware() -> dict[str, Any]:
    """Return a bounded local snapshot without starting a monitor loop."""
    logical_cpus = max(1, int(os.cpu_count() or 1))
    ram_gb = 0.0
    memory_percent = 0.0
    battery_percent: float | None = None
    battery_plugged: bool | None = None

    try:
        import psutil

        logical_cpus = max(1, int(psutil.cpu_count(logical=True) or logical_cpus))
        memory = psutil.virtual_memory()
        ram_gb = round(float(memory.total) / (1024 ** 3), 2)
        memory_percent = round(float(memory.percent), 1)
        try:
            battery = psutil.sensors_battery()
        except Exception:
            battery = None
        if battery is not None:
            battery_percent = round(_safe_number(battery.percent), 1)
            battery_plugged = bool(battery.power_plugged)
    except Exception:
        # O perfil continua funcionando mesmo se psutil estiver indisponível.
        pass

    return {
        "platform": platform.system().lower() or "unknown",
        "logical_cpus": logical_cpus,
        "ram_gb": ram_gb,
        "memory_percent": memory_percent,
        "battery_percent": battery_percent,
        "battery_plugged": battery_plugged,
    }


def choose_profile(snapshot: dict[str, Any]) -> str:
    """Choose a runtime profile using conservative resource thresholds.

    Full/vision is never selected automatically because it may install large
    optional packages and activate camera/capture paths. It remains explicit.
    """
    cpus = max(1, int(_safe_number(snapshot.get("logical_cpus"), 1)))
    ram_gb = _safe_number(snapshot.get("ram_gb"), 0.0)
    memory_percent = _safe_number(snapshot.get("memory_percent"), 0.0)

    if cpus <= 2 or (0 < ram_gb < 6) or memory_percent >= 88:
        return "ultra_lite"
    if cpus <= 4 or (0 < ram_gb < 10) or memory_percent >= 78:
        return "lite"
    return "balanced"


def _defaults_for(profile: str) -> dict[str, Any]:
    if profile == "ultra_lite":
        return {
            "ultra_lite": True,
            "essential_mode": True,
            "animation_interval_ms": 280,
            "metric_interval_ms": 30000,
            "metric_sample_seconds": 8.0,
            "camera_interval_s": 0.20,
            "camera_face_interval_s": 2.5,
            "camera_max_width": 400,
        }
    if profile == "balanced":
        return {
            "ultra_lite": False,
            "essential_mode": True,
            "animation_interval_ms": 240,
            "metric_interval_ms": 15000,
            "metric_sample_seconds": 5.0,
            "camera_interval_s": 0.12,
            "camera_face_interval_s": 1.5,
            "camera_max_width": 640,
        }
    return {
        "ultra_lite": False,
        "essential_mode": True,
        "animation_interval_ms": 260,
        "metric_interval_ms": 20000,
        "metric_sample_seconds": 8.0,
        "camera_interval_s": 0.16,
        "camera_face_interval_s": 2.0,
        "camera_max_width": 480,
    }


def resolve_performance(performance: dict[str, Any] | None) -> dict[str, Any]:
    """Merge automatic limits into a copy of the performance configuration.

    Explicit values continue to win. Auto adaptation only fills or tightens
    runtime defaults; it never writes them back to ``api_keys.json``.
    """
    source = dict(performance or {})
    env_raw = os.getenv("RAFAEL_PROFILE_OVERRIDE", "").strip()
    env_override = _normalise_profile(env_raw) if env_raw else ""
    if env_override in {"auto", "ultra_lite", "lite", "balanced", "full"}:
        source["profile"] = env_override
        source["auto_detect"] = env_override == "auto"
    requested = _normalise_profile(source.get("profile", "auto"))
    auto_detect = bool(source.get("auto_detect", requested == "auto"))
    auto_tune = bool(source.get("auto_tune", True))

    snapshot = detect_hardware() if auto_detect else {}
    selected = choose_profile(snapshot) if auto_detect else (requested or "lite")
    if selected not in {"ultra_lite", "lite", "balanced", "full"}:
        selected = "lite"
    if requested == "full" and not auto_detect:
        selected = "full"

    tuned = dict(source)
    if auto_detect:
        tuned["profile"] = selected
        tuned["auto_detected_profile"] = selected
        tuned["hardware_snapshot"] = snapshot
    else:
        tuned["profile"] = selected

    if auto_tune:
        defaults = _defaults_for(selected if selected != "full" else "balanced")
        for key, value in defaults.items():
            tuned.setdefault(key, value)

        # Sob carga de memória crítica, não iniciar workers opcionais nesta
        # sessão. Isso apenas evita concorrência; não encerra processos nem
        # tenta liberar memória automaticamente.
        if snapshot and _safe_number(snapshot.get("memory_percent")) >= 88:
            tuned["auto_memory_guard"] = True
            workers = tuned.get("background_workers")
            if isinstance(workers, dict):
                tuned["background_workers"] = {
                    name: False if name in _WORKER_NAMES else value
                    for name, value in workers.items()
                }
        else:
            tuned["auto_memory_guard"] = False
    else:
        tuned.setdefault("auto_memory_guard", False)

    return tuned


def get_profile_status(performance: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a compact, serialisable status for the voice command."""
    resolved = resolve_performance(performance or {"profile": "auto", "auto_detect": True})
    snapshot = resolved.get("hardware_snapshot") or detect_hardware()
    return {
        "requested_profile": _normalise_profile((performance or {}).get("profile", "auto")),
        "selected_profile": resolved.get("profile", "lite"),
        "auto_detect": bool(resolved.get("auto_detect", True)),
        "auto_tune": bool(resolved.get("auto_tune", True)),
        "auto_memory_guard": bool(resolved.get("auto_memory_guard", False)),
        "hardware": snapshot,
        "runtime_limits": {
            key: resolved.get(key)
            for key in (
                "animation_interval_ms",
                "metric_interval_ms",
                "metric_sample_seconds",
                "camera_interval_s",
                "camera_face_interval_s",
                "camera_max_width",
            )
        },
    }


def format_profile_status(performance: dict[str, Any] | None = None) -> str:
    status = get_profile_status(performance)
    hw = status["hardware"]
    guard = "; proteção de RAM crítica ativa" if status["auto_memory_guard"] else ""
    return (
        f"Perfil automático selecionou {status['selected_profile']}. "
        f"CPU lógica: {hw.get('logical_cpus', '?')}; RAM: {hw.get('ram_gb', '?')} GB; "
        f"uso atual de memória: {hw.get('memory_percent', '?')}%{guard}. "
        "Os ajustes valem para esta sessão e não alteram o arquivo de configuração sem confirmação."
    )
