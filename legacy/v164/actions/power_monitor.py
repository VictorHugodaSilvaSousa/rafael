"""Monitoramento local de bateria/UPS e desligamento seguro.

Não tenta descobrir ou controlar UPS via drivers proprietários. Usa apenas
telemetria disponível no sistema, com polling baixo e sem matar processos.
"""
from __future__ import annotations

import platform
import subprocess
import threading
import time
from typing import Any, Callable

try:
    import psutil
except Exception:  # pragma: no cover - dependência opcional em instalações mínimas
    psutil = None

_LOCK = threading.RLock()
_WORKER: threading.Thread | None = None
_STOP = threading.Event()
_LAST: dict[str, Any] = {}
_CALLBACK: Callable[[dict[str, Any]], None] | None = None


def _snapshot() -> dict[str, Any]:
    if psutil is None or not hasattr(psutil, "sensors_battery"):
        return {"ok": False, "supported": False, "message": "Telemetria de bateria indisponível."}
    try:
        battery = psutil.sensors_battery()
    except Exception as exc:
        return {"ok": False, "supported": True, "message": f"Falha ao ler energia: {exc}"}
    if battery is None:
        return {"ok": True, "supported": False, "on_battery": False, "message": "Nenhuma bateria foi exposta pelo sistema; UPS USB pode exigir software do fabricante."}
    secs = None if battery.secsleft in (-1, psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) else max(0, int(battery.secsleft))
    return {"ok": True, "supported": True, "percent": round(float(battery.percent), 1), "on_battery": bool(battery.power_plugged is False), "power_plugged": bool(battery.power_plugged), "seconds_left": secs, "minutes_left": None if secs is None else round(secs / 60, 1), "critical": bool(secs is not None and secs <= 600)}


def set_callback(callback: Callable[[dict[str, Any]], None] | None) -> None:
    global _CALLBACK
    _CALLBACK = callback


def _run_worker(interval: float) -> None:
    global _LAST
    previous = None
    while not _STOP.wait(max(5.0, interval)):
        current = _snapshot()
        _LAST = current
        on_battery = current.get("on_battery")
        if on_battery and previous is not True:
            current = {**current, "event": "battery_started"}
            if _CALLBACK:
                try:
                    _CALLBACK(current)
                except Exception:
                    pass
        if on_battery and current.get("critical") and previous != "critical":
            current = {**current, "event": "battery_critical"}
            if _CALLBACK:
                try:
                    _CALLBACK(current)
                except Exception:
                    pass
        previous = "critical" if current.get("critical") else on_battery


def monitor(action: str = "status", confirmed: bool = False, interval_seconds: float = 30.0) -> dict[str, Any]:
    global _WORKER, _LAST
    action = str(action or "status").strip().lower()
    if action in {"status", "snapshot", "energy"}:
        _LAST = _snapshot()
        return _LAST
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de iniciar o monitor de energia em segundo plano."}
        with _LOCK:
            if _WORKER and _WORKER.is_alive():
                return {"ok": True, "running": True, "message": "Monitor de energia já está ativo."}
            _STOP.clear()
            _WORKER = threading.Thread(target=_run_worker, args=(max(5.0, float(interval_seconds)),), daemon=True, name="rafael-power-monitor")
            _WORKER.start()
        return {"ok": True, "running": True, "interval_seconds": max(5.0, float(interval_seconds))}
    if action == "stop":
        _STOP.set()
        return {"ok": True, "running": False}
    if action in {"safe_shutdown", "shutdown_safe"}:
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme o desligamento seguro. Nenhum aplicativo será encerrado à força."}
        if platform.system().lower() != "windows":
            return {"ok": False, "supported": False, "message": "Desligamento automático configurado apenas para Windows nesta versão."}
        try:
            proc = subprocess.run(["shutdown", "/s", "/t", "60", "/d", "p:0:0"], capture_output=True, text=True, timeout=10)
            return {"ok": proc.returncode == 0, "forced": False, "grace_seconds": 60, "output": (proc.stdout or proc.stderr).strip()}
        except Exception as exc:
            return {"ok": False, "message": f"Não foi possível agendar o desligamento: {exc}"}
    return {"ok": False, "message": f"Ação de energia desconhecida: {action}"}
