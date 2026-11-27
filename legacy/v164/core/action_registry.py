"""Dynamic registry for opt-in Rafael actions.

Actions must explicitly opt in with ``@register_action``. Discovery is lazy and
never imports every action at startup; the registry scans modules only when
asked, keeping startup/memory costs low.
"""
from __future__ import annotations

import importlib
import pkgutil
import threading
from typing import Any, Callable

_REGISTRY: dict[str, Callable[..., Any]] = {}
_MODULES_LOADED = False
_LOCK = threading.RLock()


def register_action(name: str):
    key = str(name or "").strip().lower()
    if not key:
        raise ValueError("action name cannot be empty")

    def deco(fn: Callable[..., Any]):
        with _LOCK:
            _REGISTRY[key] = fn
        setattr(fn, "_rafael_action", key)
        return fn
    return deco


def discover_actions() -> None:
    global _MODULES_LOADED
    with _LOCK:
        if _MODULES_LOADED:
            return
        _MODULES_LOADED = True
    try:
        import actions
        for module_info in pkgutil.iter_modules(actions.__path__, actions.__name__ + "."):
            if module_info.name.rsplit(".", 1)[-1].startswith("_"):
                continue
            try:
                importlib.import_module(module_info.name)
            except Exception:
                # One broken optional action must not prevent the core from loading.
                continue
    except Exception:
        pass


def get_action(name: str) -> Callable[..., Any] | None:
    key = str(name or "").strip().lower()
    with _LOCK:
        fn = _REGISTRY.get(key)
    if fn is not None:
        return fn
    discover_actions()
    with _LOCK:
        return _REGISTRY.get(key)


def list_actions() -> list[str]:
    discover_actions()
    with _LOCK:
        return sorted(_REGISTRY)
