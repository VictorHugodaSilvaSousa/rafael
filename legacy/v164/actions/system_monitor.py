"""
System Monitor — background metric checks with voice alert support.
Zero subprocess calls on all platforms — uses ctypes/pynvml/psutil/wmi only.
"""
import ctypes
import math
import platform
import threading
import time
from typing import Callable


import psutil

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"

DEFAULT_THRESHOLDS = {
    "cpu":  90.0,
    "ram":  90.0,
    "temp": 85.0,
    "gpu":  95.0,
}

_COOLDOWN   = 300
_CPU_STREAK = 3
_WORKER: threading.Thread | None = None
_STOP = threading.Event()
_CALLBACK: Callable[[dict], None] | None = None
_MONITOR = None

# ── NVML DLL cache (Windows: nvml.dll, Linux: libnvidia-ml.so.1) ─────────────
_nvml_lib: object = None
_nvml_ok:  object = None   # None=untested  True=works  False=unavailable
_SENSOR_CACHE_LOCK = threading.Lock()
_SENSOR_CACHE = {"at": 0.0, "temp": -1.0, "gpu": -1.0}

# Prime psutil once so later non-blocking reads have a useful interval.
try:
    psutil.cpu_percent(interval=None)
except Exception:
    pass


def _nvml_gpu() -> float:
    """GPU utilisation via NVML — zero subprocess on all platforms."""
    global _nvml_lib, _nvml_ok
    if _nvml_ok is False:
        return -1.0
    try:
        class _Util(ctypes.Structure):
            _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

        if _nvml_lib is None:
            if _OS == "Windows":
                candidates = ("nvml", r"C:\Windows\System32\nvml.dll")
                _load = ctypes.WinDLL
            else:
                candidates = (
                    "libnvidia-ml.so.1",
                    "libnvidia-ml.so",
                    "libnvidia-ml.dylib",
                )
                _load = ctypes.CDLL
            for name in candidates:
                try:
                    lib = _load(name)
                    lib.nvmlInit_v2()
                    _nvml_lib = lib
                    break
                except Exception:
                    continue

        if _nvml_lib is None:
            _nvml_ok = False
            return -1.0

        dev = ctypes.c_void_p()
        _nvml_lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
        u = _Util()
        _nvml_lib.nvmlDeviceGetUtilizationRates(dev, ctypes.byref(u))
        _nvml_ok = True
        return float(u.gpu)
    except Exception:
        _nvml_ok = False
        return -1.0


def _get_gpu_usage() -> float:
    # pynvml — subprocess-free, works everywhere if installed
    try:
        import pynvml  # type: ignore
        pynvml.nvmlInit()
        h = pynvml.nvmlDeviceGetHandleByIndex(0)
        return float(pynvml.nvmlDeviceGetUtilizationRates(h).gpu)
    except Exception:
        pass

    return _nvml_gpu()


def _get_cpu_temp() -> float:
    # psutil — works on Linux; occasionally Windows with proper drivers
    try:
        temps = psutil.sensors_temperatures()
        for name in ["coretemp", "k10temp", "cpu_thermal", "acpitz",
                     "cpu-thermal", "zenpower", "it8688"]:
            if name in temps and temps[name]:
                return temps[name][0].current
        for entries in temps.values():
            if entries:
                return entries[0].current
    except Exception:
        pass

    # Windows: wmi module (pure Python COM, zero subprocess)
    if _OS == "Windows":
        try:
            import wmi  # type: ignore
            w = wmi.WMI(namespace="root/wmi")
            tz = w.MSAcpi_ThermalZoneTemperature()
            if tz:
                return (tz[0].CurrentTemperature / 10.0) - 273.15
        except Exception:
            pass

    return -1.0


def _slow_sensors(min_interval: float = 10.0) -> tuple[float, float]:
    """Cache driver/WMI probes so status checks do not repeatedly wake hardware."""
    now = time.monotonic()
    with _SENSOR_CACHE_LOCK:
        if now - float(_SENSOR_CACHE["at"]) < min_interval:
            return float(_SENSOR_CACHE["temp"]), float(_SENSOR_CACHE["gpu"])
    temp = _get_cpu_temp()
    gpu = _get_gpu_usage()
    with _SENSOR_CACHE_LOCK:
        _SENSOR_CACHE.update({"at": now, "temp": temp, "gpu": gpu})
    return temp, gpu


def get_resource_monitor(action: str = "snapshot", interval_seconds: float = 1.0, samples: int = 1) -> dict:
    """Return bounded CPU/RAM samples for the voice command, never a runaway background loop."""
    action = (action or "snapshot").strip().lower()
    if action not in {"snapshot", "sample", "watch"}:
        return {"ok": False, "error": "action must be snapshot, sample, or watch"}
    try:
        interval = min(max(float(interval_seconds), 0.2), 5.0)
        count = min(max(int(samples), 1), 10)
    except (TypeError, ValueError):
        return {"ok": False, "error": "interval_seconds and samples must be numeric"}
    if action == "snapshot":
        count = 1
    readings = []
    for index in range(count):
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory()
        readings.append({
            "sample": index + 1,
            "cpu_percent": round(cpu, 1),
            "ram_percent": round(ram.percent, 1),
            "ram_used_gb": round(ram.used / 1024 ** 3, 1),
            "ram_total_gb": round(ram.total / 1024 ** 3, 1),
        })
        if index + 1 < count:
            time.sleep(interval)
    cpus = [item["cpu_percent"] for item in readings]
    rams = [item["ram_percent"] for item in readings]
    return {
        "ok": True,
        "mode": action,
        "samples": readings,
        "cpu_average_percent": round(sum(cpus) / len(cpus), 1),
        "cpu_peak_percent": round(max(cpus), 1),
        "ram_average_percent": round(sum(rams) / len(rams), 1),
        "ram_peak_percent": round(max(rams), 1),
        "note": "Sampling is bounded to at most 10 readings to keep weak PCs responsive.",
    }


def get_system_status() -> dict:
    """Snapshot of current system metrics for the system_status tool."""
    cpu  = psutil.cpu_percent(interval=None)
    ram  = psutil.virtual_memory()
    temp, gpu = _slow_sensors()

    boot_time   = psutil.boot_time()
    uptime_secs = time.time() - boot_time
    uptime_h    = int(uptime_secs // 3600)
    uptime_m    = int((uptime_secs % 3600) // 60)

    return {
        "cpu_percent":   round(cpu, 1),
        "ram_percent":   round(ram.percent, 1),
        "ram_used_gb":   round(ram.used   / 1024 ** 3, 1),
        "ram_total_gb":  round(ram.total  / 1024 ** 3, 1),
        "cpu_temp_c":    round(temp, 1) if temp > 0 else None,
        "gpu_percent":   round(gpu,  1) if gpu  >= 0 else None,
        "uptime":        f"{uptime_h}h {uptime_m}m",
        "process_count": len(psutil.pids()),
    }


def set_callback(callback: Callable[[dict], None] | None) -> None:
    """Register a lightweight callback for confirmed background alerts."""
    global _CALLBACK
    _CALLBACK = callback


def _run_background(interval: float, monitor: "SystemMonitor") -> None:
    global _MONITOR
    _MONITOR = monitor
    while not _STOP.wait(interval):
        alert = monitor.check()
        if alert:
            try:
                import psutil as _ps
                from actions.skill_registry import dispatch_event
                dispatch_event("resourceAnomaly", {"message": alert, "cpu": _ps.cpu_percent(interval=None), "memory": _ps.virtual_memory().percent})
            except Exception:
                pass
            if _CALLBACK:
                try:
                    _CALLBACK({"event": "system_alert", "message": alert})
                except Exception:
                    pass


def manage_resource_alerts(action: str = "status", confirmed: bool = False, interval_seconds: float = 10.0, thresholds: dict | None = None) -> dict:
    """Start/stop/status for bounded, opt-in CPU/RAM voice alerts."""
    global _WORKER, _MONITOR
    action = str(action or "status").strip().lower()
    if action == "status":
        try:
            reported_interval = min(max(float(interval_seconds), 5.0), 300.0)
        except (TypeError, ValueError):
            reported_interval = 10.0
        return {"ok": True, "running": bool(_WORKER and _WORKER.is_alive()), "interval_seconds": reported_interval}
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ativar alertas contínuos de CPU e RAM."}
        try:
            interval = min(max(float(interval_seconds), 5.0), 300.0)
        except (TypeError, ValueError):
            return {"ok": False, "message": "interval_seconds deve ser numérico."}
        if _WORKER and _WORKER.is_alive():
            return {"ok": True, "running": True, "message": "Alertas de CPU/RAM já estão ativos."}
        clean_thresholds = {}
        for key in ("cpu", "ram", "temp", "gpu"):
            if thresholds is not None and key in thresholds:
                try:
                    value = float(thresholds[key])
                except (TypeError, ValueError):
                    return {"ok": False, "message": f"Limiar inválido para {key}."}
                if not math.isfinite(value) or not 1.0 <= value <= 100.0:
                    return {"ok": False, "message": f"Limiar fora do intervalo para {key}."}
                clean_thresholds[key] = value
        _STOP.clear()
        _MONITOR = SystemMonitor(clean_thresholds)
        _WORKER = threading.Thread(target=_run_background, args=(interval, _MONITOR), daemon=True, name="rafael-resource-alerts")
        _WORKER.start()
        return {"ok": True, "running": True, "interval_seconds": interval, "thresholds": _MONITOR.thresholds}
    if action == "stop":
        _STOP.set()
        worker = _WORKER
        if worker and worker.is_alive():
            worker.join(timeout=1.0)
        return {"ok": True, "running": bool(worker and worker.is_alive())}
    return {"ok": False, "message": "action deve ser status, start ou stop."}


class SystemMonitor:
    """
    Stateful monitor — cooldown state persists across session reconnections.
    Call check() periodically; returns a [SYSTEM_ALERT] string or None.
    """

    def __init__(self, thresholds: dict | None = None):
        self.thresholds   = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
        self._last_alert: dict[str, float] = {}
        self._cpu_streak  = 0

    def _can_alert(self, key: str) -> bool:
        return (time.monotonic() - self._last_alert.get(key, 0)) > _COOLDOWN

    def _record(self, key: str):
        self._last_alert[key] = time.monotonic()

    def check(self) -> str | None:
        try:
            cpu  = psutil.cpu_percent(interval=None)
            ram  = psutil.virtual_memory().percent
            temp, gpu = _slow_sensors()
        except Exception:
            return None

        alerts: list[str] = []

        if cpu >= self.thresholds["cpu"]:
            self._cpu_streak += 1
            if self._cpu_streak >= _CPU_STREAK and self._can_alert("cpu"):
                alerts.append(
                    f"[SYSTEM_ALERT] CPU usage has been critically high ({cpu:.0f}%) "
                    "for several seconds. Warn the user in their language and suggest "
                    "closing heavy applications."
                )
                self._record("cpu")
                self._cpu_streak = 0
        else:
            self._cpu_streak = 0

        if ram >= self.thresholds["ram"] and self._can_alert("ram"):
            alerts.append(
                f"[SYSTEM_ALERT] RAM is at {ram:.0f}% — nearly exhausted. "
                "Warn the user in their language and suggest freeing memory."
            )
            self._record("ram")

        if temp > 0 and temp >= self.thresholds["temp"] and self._can_alert("temp"):
            alerts.append(
                f"[SYSTEM_ALERT] CPU temperature is {temp:.0f}°C — above the safe limit. "
                "Warn the user in their language and advise reducing system load "
                "or checking cooling."
            )
            self._record("temp")

        if gpu >= 0 and gpu >= self.thresholds["gpu"] and self._can_alert("gpu"):
            alerts.append(
                f"[SYSTEM_ALERT] GPU load is at {gpu:.0f}%. "
                "Briefly inform the user in their language."
            )
            self._record("gpu")

        return " ".join(alerts) if alerts else None
