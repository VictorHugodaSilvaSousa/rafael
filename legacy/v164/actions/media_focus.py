"""Low-overhead media focus and time-based display automation.

The module is opt-in, local-only and conservative:
- fullscreen detection inspects only the foreground window and process name;
- media focus changes are reversible and do not close arbitrary tabs;
- brightness uses supported OS utilities only, with no shell=True;
- color temperature is best-effort and reports unsupported when no safe backend exists.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import datetime as _dt
import os
import platform
import shutil
import subprocess
import threading
from typing import Any

try:
    import psutil
except Exception:  # pragma: no cover - optional in minimal installs
    psutil = None

try:
    from actions.computer_settings import focus_mode
except Exception:  # pragma: no cover
    focus_mode = None

_OS = platform.system()
_LOCK = threading.RLock()
_STATE: dict[str, Any] = {
    "media_focus_enabled": False,
    "media_focus_active": False,
    "brightness_enabled": False,
    "last_brightness": None,
    "last_temperature": None,
}

_MEDIA_PROCESSES = {
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
    "vlc.exe", "mpv.exe", "spotify.exe", "chrome", "msedge", "firefox",
    "brave", "opera", "vlc", "mpv", "spotify",
}


def _process_name_for_window(hwnd: int) -> str:
    if not hwnd or psutil is None:
        return ""
    try:
        pid = ctypes.c_ulong()
        if _OS == "Windows":
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return psutil.Process(pid.value).name().lower()
    except (AttributeError, OSError, ValueError, psutil.Error):
        return ""
    return ""


def _windows_foreground_fullscreen() -> dict[str, Any]:
    if _OS != "Windows":
        return {"supported": False, "fullscreen": False, "reason": "windows_only_backend"}
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return {"supported": True, "fullscreen": False, "reason": "no_foreground_window"}
        rect = ctypes.wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return {"supported": True, "fullscreen": False, "reason": "window_rect_unavailable"}
        monitor = user32.MonitorFromWindow(hwnd, 2)
        info = ctypes.wintypes.MONITORINFO()
        info.cbSize = ctypes.sizeof(ctypes.wintypes.MONITORINFO)
        if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return {"supported": True, "fullscreen": False, "reason": "monitor_info_unavailable"}
        work = info.rcMonitor
        tolerance = 3
        fullscreen = (
            abs(rect.left - work.left) <= tolerance and
            abs(rect.top - work.top) <= tolerance and
            abs(rect.right - work.right) <= tolerance and
            abs(rect.bottom - work.bottom) <= tolerance
        )
        process = _process_name_for_window(hwnd)
        return {
            "supported": True,
            "fullscreen": bool(fullscreen and process in _MEDIA_PROCESSES),
            "window_fullscreen": bool(fullscreen),
            "process": process,
            "hwnd": int(hwnd),
        }
    except (AttributeError, OSError, ValueError, TypeError):
        return {"supported": False, "fullscreen": False, "reason": "windows_api_error"}


def detect_fullscreen_media() -> dict[str, Any]:
    """Detect a known media process covering the active monitor."""
    result = _windows_foreground_fullscreen()
    if result.get("supported"):
        return result
    if _OS == "Linux" and shutil.which("xprop"):
        # No process killing or input injection; this is only a capability hint.
        return {"supported": False, "fullscreen": False, "reason": "x11_backend_not_enabled"}
    return result


def _set_display_brightness(percent: int) -> dict[str, Any]:
    percent = max(10, min(100, int(percent)))
    try:
        if _OS == "Windows":
            command = (
                "$m=Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods;"
                f"$m | ForEach-Object {{ $_.WmiSetBrightness(1,{percent}) }}"
            )
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True, timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if completed.returncode == 0:
                return {"ok": True, "supported": True, "brightness": percent}
            return {"ok": False, "supported": True, "error": "windows_brightness_command_failed"}
        if _OS == "Linux" and shutil.which("brightnessctl"):
            completed = subprocess.run(["brightnessctl", "set", f"{percent}%"], capture_output=True, timeout=5)
            return {"ok": completed.returncode == 0, "supported": True, "brightness": percent}
        if _OS == "Darwin":
            return {"ok": False, "supported": False, "error": "mac_brightness_backend_not_configured"}
    except (OSError, subprocess.SubprocessError):
        return {"ok": False, "supported": True, "error": "brightness_backend_error"}
    return {"ok": False, "supported": False, "error": "brightness_backend_unavailable"}


def _set_color_temperature(kelvin: int) -> dict[str, Any]:
    kelvin = max(1800, min(6500, int(kelvin)))
    try:
        if _OS == "Linux":
            tool = shutil.which("gammastep") or shutil.which("redshift")
            if tool:
                command = [tool, "-O", str(kelvin)] if os.path.basename(tool) == "gammastep" else [tool, "-O", str(kelvin)]
                completed = subprocess.run(command, capture_output=True, timeout=8)
                return {"ok": completed.returncode == 0, "supported": True, "kelvin": kelvin}
        # Windows Night Light and macOS True Tone are not exposed through a stable,
        # safe built-in API. Do not pretend to have changed them.
        return {"ok": False, "supported": False, "kelvin": kelvin, "error": "color_temperature_backend_unavailable"}
    except (OSError, subprocess.SubprocessError):
        return {"ok": False, "supported": True, "kelvin": kelvin, "error": "temperature_backend_error"}


def _schedule_values(now: _dt.datetime | None = None) -> tuple[int, int]:
    current = now or _dt.datetime.now()
    hour = current.hour + current.minute / 60.0
    # Smooth-enough three-zone curve with no heavy math or sensor dependency.
    if 7 <= hour < 18:
        return 85, 6500
    if 18 <= hour < 22:
        return 65, 4200
    return 40, 3000


def auto_brightness(action: str = "status", confirmed: bool = False, now: _dt.datetime | None = None) -> dict[str, Any]:
    """Manage opt-in scheduled brightness; changes remain local and reversible."""
    action = str(action or "status").strip().lower()
    with _LOCK:
        if action == "status":
            return {"ok": True, **_STATE, "schedule": _schedule_values(now)}
        if action == "start":
            if not confirmed:
                return {"ok": False, "error": "explicit_confirmation_required"}
            _STATE["brightness_enabled"] = True
            brightness, temperature = _schedule_values(now)
            display = _set_display_brightness(brightness)
            color = _set_color_temperature(temperature)
            _STATE["last_brightness"] = brightness
            _STATE["last_temperature"] = temperature
            return {"ok": True, "enabled": True, "brightness_result": display, "temperature_result": color}
        if action == "apply":
            if not _STATE["brightness_enabled"]:
                return {"ok": False, "error": "auto_brightness_not_enabled"}
            brightness, temperature = _schedule_values(now)
            display = _set_display_brightness(brightness)
            color = _set_color_temperature(temperature)
            _STATE["last_brightness"] = brightness
            _STATE["last_temperature"] = temperature
            return {"ok": True, "brightness_result": display, "temperature_result": color}
        if action == "stop":
            if not confirmed:
                return {"ok": False, "error": "explicit_confirmation_required"}
            _STATE["brightness_enabled"] = False
            return {"ok": True, "enabled": False, "note": "Não restaura um valor desconhecido automaticamente."}
    return {"ok": False, "error": "invalid_action"}


def media_focus(action: str = "status", confirmed: bool = False) -> dict[str, Any]:
    """Manage opt-in focus monitoring and a reversible focus state."""
    action = str(action or "status").strip().lower()
    with _LOCK:
        if action == "status":
            return {"ok": True, **_STATE, "detection": detect_fullscreen_media()}
        if action == "start":
            if not confirmed:
                return {"ok": False, "error": "explicit_confirmation_required"}
            _STATE["media_focus_enabled"] = True
            return {"ok": True, "enabled": True, "detection": detect_fullscreen_media(), "note": "Abas não serão fechadas automaticamente."}
        if action == "poll":
            if not _STATE["media_focus_enabled"]:
                return {"ok": False, "error": "media_focus_not_enabled"}
            detection = detect_fullscreen_media()
            is_media = bool(detection.get("fullscreen"))
            if is_media and not _STATE["media_focus_active"]:
                _STATE["media_focus_active"] = True
                focus_result = focus_mode(True, confirmed=True, apps=[])
                return {"ok": True, "event": "entered", "detection": detection, "focus": focus_result}
            if not is_media and _STATE["media_focus_active"]:
                _STATE["media_focus_active"] = False
                focus_result = focus_mode(False, confirmed=True, apps=[])
                return {"ok": True, "event": "left", "detection": detection, "focus": focus_result}
            return {"ok": True, "event": "unchanged", "active": _STATE["media_focus_active"], "detection": detection}
        if action == "stop":
            if not confirmed:
                return {"ok": False, "error": "explicit_confirmation_required"}
            _STATE["media_focus_enabled"] = False
            was_active = _STATE["media_focus_active"]
            _STATE["media_focus_active"] = False
            focus_result = focus_mode(False, confirmed=True, apps=[]) if was_active and focus_mode else {"ok": True}
            return {"ok": True, "enabled": False, "focus": focus_result}
    return {"ok": False, "error": "invalid_action"}


__all__ = ["detect_fullscreen_media", "media_focus", "auto_brightness"]
