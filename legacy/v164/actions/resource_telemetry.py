from __future__ import annotations

import platform
import socket
import time
from typing import Any

import psutil

_LAST_IO = None
_LAST_IO_AT = None


def _temperatures() -> dict[str, float]:
    temps: dict[str, float] = {}
    try:
        for name, entries in psutil.sensors_temperatures(fahrenheit=False).items():
            for idx, entry in enumerate(entries):
                current = getattr(entry, "current", None)
                if current is not None:
                    key = f"{name}:{idx}"
                    temps[key] = round(float(current), 1)
    except Exception:
        pass
    return temps


def _network_rate() -> dict[str, float]:
    global _LAST_IO, _LAST_IO_AT
    counters = psutil.net_io_counters()
    now = time.monotonic()
    rx = tx = 0.0
    if _LAST_IO is not None and _LAST_IO_AT is not None:
        dt = max(0.05, now - _LAST_IO_AT)
        rx = max(0.0, counters.bytes_recv - _LAST_IO.bytes_recv) * 8 / dt / 1_000_000
        tx = max(0.0, counters.bytes_sent - _LAST_IO.bytes_sent) * 8 / dt / 1_000_000
    _LAST_IO, _LAST_IO_AT = counters, now
    return {"download_mbps": round(rx, 2), "upload_mbps": round(tx, 2)}


def _latency(host: str = "1.1.1.1", port: int = 443, timeout: float = 1.2) -> float | None:
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return round((time.perf_counter() - started) * 1000, 1)
    except Exception:
        return None


def resource_telemetry(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    params = dict(parameters or {})
    action = str(params.get("action", "status")).lower().strip()
    samples = max(1, min(int(params.get("samples", 1) or 1), 10))
    interval = max(0.25, min(float(params.get("interval_seconds", 1.0) or 1.0), 5.0))

    def sample() -> dict[str, Any]:
        disk_path = "C:\\" if platform.system() == "Windows" else "/"
        try:
            disk = psutil.disk_usage(disk_path).percent
        except Exception:
            disk = None
        data = {
            "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
            "memory_percent": round(psutil.virtual_memory().percent, 1),
            "memory_available_mb": round(psutil.virtual_memory().available / 1024 / 1024, 1),
            "disk_percent": round(disk, 1) if disk is not None else None,
            "network": _network_rate(),
            "latency_ms": _latency(),
            "temperatures_c": _temperatures(),
            "platform": platform.platform(),
        }
        return data

    if player:
        try:
            player.write_log(f"[Telemetry] {action}")
        except Exception:
            pass

    results = []
    for idx in range(samples):
        results.append(sample())
        if idx < samples - 1:
            time.sleep(interval)
    return {
        "ok": True,
        "action": action,
        "samples": results,
        "realtime": action in {"watch", "monitor"},
        "note": "As taxas de rede são throughput observado no adaptador, não um speedtest máximo sustentado.",
    }
