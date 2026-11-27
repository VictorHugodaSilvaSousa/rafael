"""Painel local, somente leitura, de perfil, workers e dependências opcionais."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _ROOT / "config" / "api_keys.json"


def _read_config() -> dict[str, Any]:
    try:
        data = json.loads(_CONFIG.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def capability_status(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    config = _read_config()
    performance = config.get("performance") if isinstance(config.get("performance"), dict) else {}
    workers = performance.get("background_workers") if isinstance(performance.get("background_workers"), dict) else {}
    optional = {
        "opencv": importlib.util.find_spec("cv2") is not None,
        "mss": importlib.util.find_spec("mss") is not None,
        "rarfile": importlib.util.find_spec("rarfile") is not None,
        "psutil": importlib.util.find_spec("psutil") is not None,
        "ollama_client": importlib.util.find_spec("ollama") is not None,
    }
    masked = {
        "profile": performance.get("profile", "auto"),
        "ultra_lite": bool(performance.get("ultra_lite", False)),
        "essential_mode": bool(performance.get("essential_mode", True)),
        "metric_interval_ms": performance.get("metric_interval_ms"),
        "background_workers": {str(key): bool(value) for key, value in workers.items()},
    }
    return {
        "ok": True,
        "local_only": True,
        "performance": masked,
        "optional_dependencies": optional,
        "camera": {"available": optional["opencv"], "active": False, "activation": "somente por comando"},
        "screen_capture": {"available": optional["mss"], "active": False, "activation": "somente por comando"},
        "network_search": {"active": False, "activation": "somente quando solicitado"},
        "continuous_workers": {"active": any(workers.values()) if workers else False, "configured": masked["background_workers"]},
        "message": "Consulta somente leitura; nenhuma câmera, captura, rede ou tarefa contínua foi ativada.",
    }


__all__ = ["capability_status"]
