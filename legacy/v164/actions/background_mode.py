"""Low-resource background mode for Rafael.

Keeps the assistant process alive while removing the most expensive continuous
UI work. Audio/microphone/session transport are deliberately untouched.
"""
from __future__ import annotations

import platform
import threading
from typing import Any

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None

_LOCK = threading.RLock()
_ENABLED = False
_PREVIOUS_PRIORITY: Any = None


def _set_process_priority(background: bool) -> dict[str, Any]:
    global _PREVIOUS_PRIORITY
    if psutil is None:
        return {"ok": False, "changed": False, "reason": "psutil indisponível"}
    try:
        proc = psutil.Process()
        system = platform.system()
        if system == "Windows":
            normal = getattr(psutil, "NORMAL_PRIORITY_CLASS", 32)
            below = getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", 16384)
            if background:
                if _PREVIOUS_PRIORITY is None:
                    try:
                        _PREVIOUS_PRIORITY = proc.nice()
                    except Exception:
                        _PREVIOUS_PRIORITY = normal
                proc.nice(below)
                return {"ok": True, "changed": True, "priority": "below_normal"}
            restore = _PREVIOUS_PRIORITY if _PREVIOUS_PRIORITY is not None else normal
            try:
                proc.nice(restore)
            finally:
                _PREVIOUS_PRIORITY = None
            return {"ok": True, "changed": True, "priority": "restored"}
        return {"ok": True, "changed": False, "reason": "prioridade específica implementada apenas no Windows"}
    except Exception as exc:
        return {"ok": False, "changed": False, "reason": f"prioridade não alterada: {type(exc).__name__}"}


def set_background(player, enabled: bool) -> dict[str, Any]:
    """Enable/disable low-power UI background mode.

    The UI call must be thread-safe. The assistant's audio and microphone path
    is never stopped or reconfigured here.
    """
    global _ENABLED
    enabled = bool(enabled)
    with _LOCK:
        _ENABLED = enabled
        ui_result = {"ok": True}
        try:
            if hasattr(player, "set_background_mode"):
                ui_result = player.set_background_mode(enabled) or ui_result
        except Exception as exc:
            ui_result = {"ok": False, "reason": f"UI: {type(exc).__name__}: {exc}"}
        priority = _set_process_priority(enabled)
        return {
            "ok": bool(ui_result.get("ok", True)),
            "enabled": _ENABLED,
            "profile": "background_lite" if enabled else "foreground",
            "audio_microphone": "preservados",
            "ui_polling": "pausado" if enabled else "restaurado",
            "process_priority": priority,
            "message": (
                "Modo segundo plano ativado. A HUD e as atualizações visuais contínuas foram pausadas; áudio e microfone continuam ativos."
                if enabled
                else "Modo segundo plano desativado. A interface visual foi restaurada."
            ),
        }


def status(player=None) -> dict[str, Any]:
    with _LOCK:
        return {
            "ok": True,
            "enabled": _ENABLED,
            "profile": "background_lite" if _ENABLED else "foreground",
            "audio_microphone": "preservados",
            "message": "Modo segundo plano ativo." if _ENABLED else "Modo segundo plano inativo.",
        }


def background_mode(action: str = "status", player=None) -> dict[str, Any]:
    action = str(action or "status").strip().lower()
    if action in {"on", "enable", "enabled", "activate", "ativar", "ativado"}:
        return set_background(player, True)
    if action in {"off", "disable", "disabled", "deactivate", "desativar", "desativado"}:
        return set_background(player, False)
    if action == "toggle":
        return set_background(player, not _ENABLED)
    return status(player)
