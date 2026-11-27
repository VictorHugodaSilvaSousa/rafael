"""Local-first mobile/desktop handoff state."""
from __future__ import annotations
import json, os, time
from pathlib import Path
from typing import Any

STATE = Path(__file__).resolve().parents[1] / "memory" / "mobile_handoff.json"
MAX_TEXT = 4000

def update(source: str, task: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = {"schema": 1, "source": str(source or "unknown")[:40], "task": str(task or "")[:MAX_TEXT], "context": dict(context or {}), "updated_at": time.time()}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)
    return {"ok": True, "state": payload}

def read() -> dict[str, Any]:
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return {"ok": True, "state": data}
    except (OSError, json.JSONDecodeError, TypeError):
        return {"ok": True, "state": None}

def clear() -> dict[str, Any]:
    try: STATE.unlink(missing_ok=True)
    except OSError: pass
    return {"ok": True}
