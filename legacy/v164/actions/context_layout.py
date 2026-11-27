"""Context-aware desktop layouts with a dry-run default."""
from __future__ import annotations

import platform
from typing import Any

try:
    import pygetwindow as gw  # type: ignore
except Exception:  # pragma: no cover
    gw = None

_KEYWORDS = {
    "programming": ("code", "visual studio", "pycharm", "cursor", "terminal", "powershell", "idle"),
    "gaming": ("steam", "epic games", "valorant", "minecraft", "game", "discord"),
    "studying": ("pdf", "word", "chrome", "edge", "firefox", "notion", "calibre"),
}


def _windows() -> list[Any]:
    if gw is None or platform.system() != "Windows":
        return []
    try:
        return [w for w in gw.getAllWindows() if getattr(w, "title", "").strip()]
    except Exception:
        return []


def detect_context() -> dict:
    active = ""
    if gw is not None and platform.system() == "Windows":
        try:
            active = (gw.getActiveWindow().title or "").strip()
        except Exception:
            pass
    lowered = active.lower()
    context = "general"
    for name, words in _KEYWORDS.items():
        if any(word in lowered for word in words):
            context = name
            break
    return {"ok": True, "context": context, "active_window": active, "windows_available": len(_windows())}


def _plan(context: str, windows: list[Any]) -> list[dict]:
    names = [getattr(w, "title", "").strip() for w in windows]
    return [{"window": name, "role": "primary" if i == 0 else "secondary"} for i, name in enumerate(names[:4])]


def context_layout(action: str = "detect", context: str = "auto", confirm: bool = False) -> dict:
    action = (action or "detect").strip().lower()
    if action not in {"detect", "plan", "apply"}:
        return {"ok": False, "error": "action must be detect, plan, or apply"}
    detected = detect_context()
    selected = detected["context"] if context in {"", "auto", None} else str(context).lower()
    if selected not in {"programming", "gaming", "studying", "general"}:
        return {"ok": False, "error": "context must be programming, gaming, studying, or general"}
    windows = _windows()
    plan = _plan(selected, windows)
    if action in {"detect", "plan"}:
        return {"ok": True, "action": action, "context": selected, "detected": detected, "plan": plan}
    if not confirm:
        return {"ok": False, "requires_confirmation": True, "context": selected, "plan": plan}
    if platform.system() != "Windows" or not windows:
        return {"ok": False, "context": selected, "error": "Window arrangement is available only with visible Windows windows."}
    # Conservative application: only restore/minimize state is touched; no process is closed.
    for index, window in enumerate(windows[:4]):
        try:
            if index == 0:
                window.restore()
                window.activate()
            else:
                window.minimize()
        except Exception:
            continue
    return {"ok": True, "applied": True, "context": selected, "note": "No process was closed; wallpaper was not changed automatically."}
