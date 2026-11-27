import copy
import json
import os
import sys
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR    = get_base_dir()
CONFIG_DIR  = BASE_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "api_keys.json"
_CONFIG_CACHE: dict[str, object] = {"mtime_ns": None, "data": None}


def _invalidate_cache(data: dict | None = None) -> None:
    """Keep getters fast while making writes immediately visible in-process."""
    _CONFIG_CACHE["mtime_ns"] = None
    _CONFIG_CACHE["data"] = copy.deepcopy(data) if isinstance(data, dict) else None


def _cache_current(data: dict) -> dict:
    snapshot = copy.deepcopy(data)
    _CONFIG_CACHE["mtime_ns"] = CONFIG_FILE.stat().st_mtime_ns
    _CONFIG_CACHE["data"] = snapshot
    return copy.deepcopy(snapshot)

def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

def config_exists() -> bool:
    return CONFIG_FILE.exists()

def save_api_keys(gemini_api_key: str) -> None:
    ensure_config_dir()

    data: dict = {}
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}

    from core.secret_store import store_secret

    # No cofre do Windows quando possível; o arquivo só guarda a chave se não houver cofre.
    data["gemini_api_key"] = "" if store_secret("gemini_api_key", gemini_api_key) else gemini_api_key.strip()

    CONFIG_FILE.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8"
    )
    _invalidate_cache(data)

def load_api_keys() -> dict:
    """Read configuration once per file mtime instead of reparsing every getter call."""
    if not CONFIG_FILE.exists():
        _invalidate_cache({})
        return {}
    try:
        mtime_ns = CONFIG_FILE.stat().st_mtime_ns
        if _CONFIG_CACHE.get("mtime_ns") == mtime_ns and isinstance(_CONFIG_CACHE.get("data"), dict):
            return copy.deepcopy(_CONFIG_CACHE["data"])
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
        return _cache_current(data)
    except Exception as e:
        print(f"❌ Failed to load api_keys.json: {e}")
        _invalidate_cache({})
        return {}

def get_gemini_key() -> str | None:
    from core.secret_store import gemini_api_key
    return gemini_api_key(CONFIG_FILE) or None

def is_configured() -> bool:
    key = get_gemini_key()
    return bool(key and len(key) > 15)


DEFAULT_ASSISTANT_NAME = "Rafael"
DEFAULT_USER_NAME = "Usuário"


def _clean_display_name(value: str | None, fallback: str) -> str:
    """Normalize a display name without allowing empty or oversized values."""
    cleaned = " ".join(str(value or "").strip().split())
    return cleaned[:40] or fallback


def get_assistant_name() -> str:
    """Return the configured assistant name, defaulting to Rafael."""
    return _clean_display_name(load_api_keys().get("assistant_name"), DEFAULT_ASSISTANT_NAME)


def get_user_name() -> str:
    """Return the configured user name, defaulting to o usuário."""
    return _clean_display_name(load_api_keys().get("user_name"), DEFAULT_USER_NAME)


def get_name_aliases() -> dict[str, list[str]]:
    """Return safe aliases for the assistant and user."""
    data = load_api_keys()
    return {
        "assistant": [str(x) for x in data.get("assistant_aliases", ["Rafael", "JARVIS"]) if str(x).strip()],
        "user": [str(x) for x in data.get("user_aliases", ["Usuário"]) if str(x).strip()],
    }


def save_assistant_config(assistant_name: str, user_name: str) -> None:
    """Persist display names while preserving aliases and unrelated settings."""
    ensure_config_dir()
    data: dict = load_api_keys()
    data["assistant_name"] = _clean_display_name(assistant_name, DEFAULT_ASSISTANT_NAME)
    data["user_name"] = _clean_display_name(user_name, DEFAULT_USER_NAME)
    data.setdefault("assistant_aliases", ["Rafael", "JARVIS"])
    data.setdefault("user_aliases", ["Usuário"])
    CONFIG_FILE.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    _invalidate_cache(data)


def save_display_name(name_type: str, name: str) -> str:
    """Change one display name and return the normalized value."""
    ensure_config_dir()
    data = load_api_keys()
    if name_type == "assistant":
        normalized = _clean_display_name(name, DEFAULT_ASSISTANT_NAME)
        data["assistant_name"] = normalized
    elif name_type == "user":
        normalized = _clean_display_name(name, DEFAULT_USER_NAME)
        data["user_name"] = normalized
    else:
        raise ValueError("name_type must be assistant or user")
    CONFIG_FILE.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    _invalidate_cache(data)
    return normalized


def get_brief_enabled() -> bool:
    # O briefing faz chamadas e áudio adicionais; no perfil essencial ele é opt-in.
    return load_api_keys().get("morning_brief_enabled", False)


def get_live_voice() -> str:
    """Return the configured Gemini Live voice.

    The default is an even, firm voice selected for a calm, analytical
    assistant persona inspired by the requested style, without imitating a
    specific actor or fictional character exactly.
    """
    return (
        os.environ.get("MARK_LIVE_VOICE")
        or load_api_keys().get("live_voice", "Kore")
        or "Kore"
    )


def save_live_voice(voice_name: str) -> None:
    """Persist the Gemini Live voice name in the shared config file."""
    ensure_config_dir()
    data: dict = load_api_keys()
    data["live_voice"] = voice_name.strip() or "Kore"
    CONFIG_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")
    _invalidate_cache(data)


def save_brief_enabled(enabled: bool) -> None:
    ensure_config_dir()
    data: dict = {}
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["morning_brief_enabled"] = enabled
    CONFIG_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")
    _invalidate_cache(data)
