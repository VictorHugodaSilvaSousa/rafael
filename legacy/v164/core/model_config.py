"""Central model selection for local-first, Lite-friendly text generation.

The value can be overridden with MARK_TEXT_MODEL or config/api_keys.json
(text_model). No credential is read or logged here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_TEXT_MODEL = "gemini-3.5-flash-lite"
LEGACY_TEXT_MODELS = {
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
}


def _base_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def get_text_model() -> str:
    """Return the configured text model, defaulting to the lightweight current model."""
    env_value = str(os.environ.get("MARK_TEXT_MODEL", "")).strip()
    if env_value:
        return env_value.removeprefix("models/")

    try:
        config_path = _base_dir() / "config" / "api_keys.json"
        with config_path.open("r", encoding="utf-8") as handle:
            config = json.load(handle)
        value = str(config.get("text_model", "") or "").strip()
        if value:
            return value.removeprefix("models/")
    except (OSError, ValueError, TypeError, AttributeError):
        pass

    return DEFAULT_TEXT_MODEL


def is_legacy_model(model: str) -> bool:
    return str(model or "").removeprefix("models/") in LEGACY_TEXT_MODELS
