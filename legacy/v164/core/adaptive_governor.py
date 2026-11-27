"""Adaptive decision/reward and resource governor for Rafael.

Lightweight, local-only state. Rewards are intentionally implicit and reversible:
positive feedback is delayed 30s, corrections/interruptions are negative, and
latency penalties suppress slow routes without disabling the assistant.
"""
from __future__ import annotations

import json, os, threading, time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "memory" / "rafael_engine_v2"
ENGINE.mkdir(parents=True, exist_ok=True)
REWARD_PATH = ENGINE / "9c2cf436ff3d.json"
PENDING_PATH = ENGINE / "pending_rewards.json"
ROUTE_PATH = ENGINE / "route_penalties.json"

_lock = threading.RLock()


def _read(path: Path, default: Any):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError): return default


def _write(path: Path, data: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _key(route: str, decision: str = "default") -> str:
    raw = " ".join(f"{route}".strip().lower().split()) or "unknown"
    dec = " ".join(f"{decision}".strip().lower().split()) or "default"
    return f"{raw}::{dec}"[:180]


def register_decision(route: str, decision: str = "default", *, metadata: dict[str, Any] | None = None, delay_s: float = 30.0) -> dict[str, Any]:
    now = time.time(); key = _key(route, decision)
    with _lock:
        pending = _read(PENDING_PATH, [])
        if not isinstance(pending, list): pending = []
        pending.append({"id": f"{int(now*1000)}-{abs(hash(key))%100000}", "key": key, "route": route[:100], "decision": decision[:120], "created_at": now, "expires_at": now + max(0.01, float(delay_s)), "metadata": metadata or {}})
        _write(PENDING_PATH, pending[-200:])
    return {"ok": True, "pending_id": pending[-1]["id"], "key": key, "expires_at": pending[-1]["expires_at"]}


def _apply(key: str, reward: float, reason: str) -> dict[str, Any]:
    data = _read(REWARD_PATH, {"version": 1, "decisions": {}})
    decisions = data.setdefault("decisions", {})
    item = decisions.setdefault(key, {"count": 0, "reward_sum": 0.0, "weight": 0.0})
    item["count"] = int(item.get("count", 0)) + 1
    item["reward_sum"] = float(item.get("reward_sum", 0.0)) + float(reward)
    item["weight"] = max(-20.0, min(20.0, float(item.get("weight", 0.0)) + float(reward)))
    item["last_reward"] = float(reward); item["last_reason"] = reason; item["updated_at"] = time.time()
    _write(REWARD_PATH, data)
    return item


def observe_user_feedback(text: str, *, explicit: str | None = None) -> dict[str, Any]:
    """Apply pending positive/negative feedback from the next user turn."""
    normalized = " ".join((text or "").lower().split())
    negative_terms = ("não", "nao", "errado", "incorreto", "pare", "cancela", "cancelar", "não era isso", "nao era isso", "corrija", "corrigir")
    positive_terms = ("perfeito", "obrigado", "obrigada", "isso", "certo", "funcionou", "ótimo", "otimo")
    event = explicit or ("negative" if any(t in normalized for t in negative_terms) else "positive" if any(t in normalized for t in positive_terms) else None)
    if not event: return {"ok": True, "applied": 0, "reason": "neutral"}
    reward = -1.0 if event == "negative" else 0.25
    now = time.time(); applied = 0
    with _lock:
        pending = _read(PENDING_PATH, [])
        keep=[]
        for item in pending if isinstance(pending, list) else []:
            if now <= float(item.get("expires_at", 0)):
                _apply(str(item.get("key", "unknown")), reward, f"user_{event}")
                applied += 1
            else:
                # Positive delayed reward is handled by settle_expired().
                keep.append(item)
        _write(PENDING_PATH, keep[-200:])
    return {"ok": True, "applied": applied, "feedback": event}


def settle_expired() -> dict[str, Any]:
    """Reward decisions that survived 30s without correction."""
    now = time.time(); settled=0; keep=[]
    with _lock:
        pending = _read(PENDING_PATH, [])
        for item in pending if isinstance(pending, list) else []:
            if now >= float(item.get("expires_at", 0)):
                _apply(str(item.get("key", "unknown")), 1.0, "implicit_no_correction_30s")
                settled += 1
            else: keep.append(item)
        _write(PENDING_PATH, keep[-200:])
    return {"ok": True, "settled": settled}


def penalize_latency(route: str, elapsed_s: float, threshold_s: float = 1.5) -> dict[str, Any]:
    elapsed = max(0.0, float(elapsed_s)); slow = elapsed > threshold_s
    if not slow: return {"ok": True, "penalized": False, "elapsed_s": round(elapsed,3), "threshold_s": threshold_s}
    with _lock:
        data = _read(ROUTE_PATH, {})
        item = data.setdefault(route, {"penalties": 0, "avg_latency_s": elapsed, "force_fallback": False})
        item["penalties"] += 1
        n = int(item["penalties"])
        item["avg_latency_s"] = ((float(item.get("avg_latency_s", elapsed))*(n-1)) + elapsed) / n
        item["force_fallback"] = bool(item["penalties"] >= 2 or elapsed >= 3.0)
        item["updated_at"] = time.time()
        _write(ROUTE_PATH, data)
    return {"ok": True, "penalized": True, "route": route, "elapsed_s": round(elapsed,3), "force_fallback": item["force_fallback"]}


def route_policy(route: str) -> dict[str, Any]:
    item = _read(ROUTE_PATH, {}).get(route, {})
    return {"ok": True, "route": route, "force_fallback": bool(item.get("force_fallback", False)), "penalties": int(item.get("penalties", 0)), "avg_latency_s": float(item.get("avg_latency_s", 0.0))}
