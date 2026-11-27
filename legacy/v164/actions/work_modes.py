"""Lightweight reversible work, focus, gaming and study modes.

Modes never change CPU/GPU clocks, kill arbitrary processes, or bypass OS security.
Every mode change that affects notifications, power plans, or applications requires
explicit confirmation. State is stored locally so a later restore can undo changes.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_STATE_PATH = _ROOT / "memory" / "work_modes_state.json"
_OS = platform.system()
_WINDOWS_FOCUS_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"
# Windows built-in plans; no clocks or driver settings are touched.
_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
_HIGH_PERFORMANCE = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"


def _run(command: list[str], timeout: int = 8) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                              encoding="utf-8", errors="replace")
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)


def _load_state() -> dict[str, Any]:
    try:
        if _STATE_PATH.exists():
            data = json.loads(_STATE_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        pass
    return {}


def _save_state(data: dict[str, Any]) -> None:
    _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = _STATE_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(_STATE_PATH)


def _current_power_plan() -> str | None:
    if _OS != "Windows" or not shutil.which("powercfg"):
        return None
    code, out, _ = _run(["powercfg", "/getactivescheme"])
    if code != 0:
        return None
    match = re.search(r"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", out)
    return match.group(1).lower() if match else None


def _set_power_plan(guid: str) -> dict[str, Any]:
    if _OS != "Windows":
        return {"ok": False, "supported": False, "message": "Plano de energia automático disponível apenas no Windows."}
    code, out, err = _run(["powercfg", "/setactive", guid])
    return {"ok": code == 0, "output": out or err, "plan": guid}


def _set_windows_notifications(enabled: bool) -> dict[str, Any]:
    if _OS != "Windows":
        return {"ok": False, "supported": False}
    # HKCU requires no administrator privileges and is reversible.
    value = "1" if enabled else "0"
    code, out, err = _run([
        "reg", "add", _WINDOWS_FOCUS_KEY, "/v", "NOC_GLOBAL_SETTING_TOASTS_ENABLED",
        "/t", "REG_DWORD", "/d", value, "/f",
    ])
    return {"ok": code == 0, "output": out or err, "notifications_enabled": enabled}


def _set_notifications(enabled: bool) -> dict[str, Any]:
    if _OS == "Windows":
        return _set_windows_notifications(enabled)
    if _OS == "Linux" and shutil.which("gsettings"):
        value = "true" if enabled else "false"
        code, out, err = _run(["gsettings", "set", "org.gnome.desktop.notifications", "show-banners", value])
        return {"ok": code == 0, "output": out or err, "notifications_enabled": enabled}
    if _OS == "Darwin" and shutil.which("defaults"):
        value = "false" if enabled else "true"
        code, out, err = _run(["defaults", "write", "com.apple.notificationcenterui", "doNotDisturb", "-bool", value])
        return {"ok": code == 0, "output": out or err, "notifications_enabled": enabled}
    return {"ok": False, "supported": False, "message": "O sistema não expôs um controle seguro de notificações."}


def _mode_plan(mode: str) -> dict[str, Any]:
    common = {"notifications": False, "power": "balanced", "close_apps": []}
    if mode == "work":
        return {**common, "name": "Trabalho", "description": "Notificações silenciadas e energia equilibrada."}
    if mode == "ultra_focus":
        return {**common, "name": "Ultra Foco", "description": "Notificações silenciadas; nenhum processo é fechado automaticamente."}
    if mode == "game":
        return {"name": "Jogo", "notifications": False, "power": "high_performance", "close_apps": [],
                "description": "Notificações silenciadas e plano Alto desempenho, quando suportado."}
    if mode == "study":
        return {**common, "name": "Estudo", "description": "Notificações silenciadas e energia equilibrada para estudar."}
    raise ValueError("modo deve ser work, ultra_focus, game ou study")


def work_mode(mode: str = "status", enable: bool = True, confirmed: bool = False) -> dict[str, Any]:
    """Apply, restore, or inspect a reversible mode."""
    action = (mode or "status").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {"trabalho": "work", "foco": "ultra_focus", "ultrafoco": "ultra_focus", "jogo": "game", "estudo": "study", "desligar": "restore", "normal": "restore"}
    action = aliases.get(action, action)
    if action in {"status", "listar"}:
        state = _load_state()
        return {"ok": True, "active_mode": state.get("active_mode"), "state": state}
    if action in {"restore", "off", "disable"} or not enable:
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de restaurar notificações e energia."}
        state = _load_state()
        notifications = _set_notifications(True)
        old_plan = state.get("previous_power_plan")
        power = _set_power_plan(old_plan or _BALANCED) if _OS == "Windows" else {"ok": True, "skipped": True}
        state = {}
        _save_state(state)
        return {"ok": notifications.get("ok", False) and power.get("ok", True), "restored": True, "notifications": notifications, "power": power}
    if action not in {"work", "ultra_focus", "game", "study"}:
        return {"ok": False, "error": "modo desconhecido; use work, ultra_focus, game, study, restore ou status"}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "mode": action, "message": "Confirme antes de alterar notificações ou plano de energia."}
    plan = _mode_plan(action)
    state = _load_state()
    if not state.get("active_mode"):
        state["previous_power_plan"] = _current_power_plan()
    notifications = _set_notifications(False)
    if plan["power"] == "high_performance":
        power = _set_power_plan(_HIGH_PERFORMANCE)
    else:
        power = _set_power_plan(_BALANCED) if _OS == "Windows" else {"ok": True, "skipped": True}
    state.update({"active_mode": action, "notifications_silenced": notifications.get("ok", False), "power": power})
    _save_state(state)
    return {"ok": notifications.get("ok", False) and power.get("ok", True), "mode": action, "plan": plan, "notifications": notifications, "power": power,
            "note": "Nenhum clock de CPU/GPU foi alterado e nenhum processo foi encerrado automaticamente."}


if __name__ == "__main__":
    print(json.dumps(work_mode("status"), ensure_ascii=False, indent=2))
