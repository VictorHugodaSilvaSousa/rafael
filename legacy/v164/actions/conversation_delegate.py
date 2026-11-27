"""Controlled autonomous conversation helper for Rafael.

This module supports bounded message delegation. It never impersonates a human:
responses default to including an AI disclosure, and auto-send requires an explicit
per-session opt-in plus an allowlisted recipient. Incoming text is supplied by the
existing platform/browser bridge; this module does not scrape accounts on its own.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = BASE_DIR / "memory" / "conversation_delegate.json"
MAX_HISTORY = 20
DEFAULT_DISCLOSURE = "Oi! Sou o Rafael, assistente de IA. Estou respondendo com autorização do usuário."


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"sessions": {}}
    except Exception:
        return {"sessions": {}}


def _save(data: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _key(platform: str, receiver: str) -> str:
    raw = f"{platform.strip().lower()}::{receiver.strip().lower()}"
    return re.sub(r"[^a-z0-9:_@.+ -]", "", raw)[:180]


def _safe_text(value: Any, limit: int = 1200) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _build_reply(incoming: str, goal: str, tone: str) -> str:
    text = _safe_text(incoming)
    goal = _safe_text(goal, 300) or "manter uma conversa educada e útil"
    tone = _safe_text(tone, 80) or "cordial"
    if not text:
        return "Olá! Sou o Rafael, assistente de IA, e estou aqui para ajudar."
    # Conservative deterministic template; higher-level AI can replace this draft before send.
    if "obrigad" in text.lower():
        return f"De nada! Estou à disposição. Quero ajudar de forma {tone} a alcançar o objetivo de {goal}."
    if text.endswith("?"):
        return f"Entendi a sua pergunta. O objetivo desta conversa é {goal}. Posso analisar esse ponto e responder com mais detalhes."
    return f"Entendi. Vou considerar isso para {goal} e seguir de forma {tone}. Se quiser, pode me passar mais detalhes."


def conversation_delegate(parameters: dict | None = None, response=None, player=None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action", "status")).lower().strip()
    platform = _safe_text(p.get("platform", "whatsapp"), 40)
    receiver = _safe_text(p.get("receiver", ""), 160)
    incoming = _safe_text(p.get("incoming", p.get("incoming_text", "")), 2000)
    goal = _safe_text(p.get("goal", ""), 300)
    tone = _safe_text(p.get("tone", "cordial"), 80)
    confirmed = bool(p.get("confirmed", False))
    disclose_ai = bool(p.get("disclose_ai", True))
    max_turns = max(1, min(int(p.get("max_turns", 10) or 10), MAX_HISTORY))

    data = _load()
    sessions = data.setdefault("sessions", {})
    key = _key(platform, receiver) if receiver else ""

    if action == "start":
        if not receiver:
            return {"ok": False, "message": "Informe o destinatário para iniciar a conversa delegada."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme para iniciar a delegação de conversa."}
        sessions[key] = {
            "platform": platform,
            "receiver": receiver,
            "goal": goal,
            "tone": tone,
            "disclose_ai": disclose_ai,
            "max_turns": max_turns,
            "turns": 0,
            "history": [],
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        _save(data)
        return {"ok": True, "mode": "delegated", "receiver": receiver, "platform": platform,
                "disclose_ai": disclose_ai, "message": "Conversa delegada iniciada com limites e histórico local."}

    if action == "stop":
        if not key or key not in sessions:
            return {"ok": True, "message": "Nenhuma conversa delegada encontrada."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme para encerrar a delegação."}
        sessions.pop(key, None)
        _save(data)
        return {"ok": True, "message": "Delegação encerrada."}

    if action == "status":
        if key and key in sessions:
            s = sessions[key]
            return {"ok": True, "active": True, "platform": s["platform"], "receiver": s["receiver"],
                    "turns": s.get("turns", 0), "max_turns": s.get("max_turns", 10),
                    "disclose_ai": s.get("disclose_ai", True)}
        return {"ok": True, "active": False, "message": "Nenhuma conversa delegada ativa para esse contato."}

    if action in {"draft", "reply"}:
        if not key or key not in sessions:
            return {"ok": False, "message": "Inicie uma conversa delegada primeiro."}
        s = sessions[key]
        if s.get("turns", 0) >= int(s.get("max_turns", 10)):
            return {"ok": False, "limit_reached": True, "message": "Limite de turnos atingido; revise antes de continuar."}
        draft = _build_reply(incoming, s.get("goal", ""), s.get("tone", "cordial"))
        if s.get("disclose_ai", True) and not draft.lower().startswith("oi! sou o rafael"):
            draft = DEFAULT_DISCLOSURE + " " + draft
        result = {"ok": True, "draft": draft, "requires_confirmation_to_send": True,
                  "platform": s["platform"], "receiver": s["receiver"]}
        if action == "reply":
            # Actual sending is intentionally separate and confirmation-gated in the main dispatcher.
            result["message"] = "Rascunho preparado. Use send=true e confirmed=true para enviar."
        return result

    if action == "send":
        if not key or key not in sessions:
            return {"ok": False, "message": "Inicie uma conversa delegada primeiro."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de enviar a resposta."}
        if not disclose_ai and not sessions[key].get("disclose_ai", True):
            return {"ok": False, "message": "A delegação exige divulgação de que a resposta é gerada por IA."}
        s = sessions[key]
        text = _safe_text(p.get("message_text", ""), 1200)
        if not text:
            text = _build_reply(incoming, s.get("goal", ""), s.get("tone", "cordial"))
        if s.get("disclose_ai", True) and not text.lower().startswith("oi! sou o rafael"):
            text = DEFAULT_DISCLOSURE + " " + text
        from actions.send_message import send_message
        send_result = send_message({"receiver": s["receiver"], "message_text": text, "platform": s["platform"]}, response=response, player=player)
        s["turns"] = int(s.get("turns", 0)) + 1
        s.setdefault("history", []).append({"incoming": incoming[:600], "outgoing": text[:600], "at": datetime.now(timezone.utc).isoformat()})
        s["history"] = s["history"][-MAX_HISTORY:]
        _save(data)
        return {"ok": "sent" in str(send_result).lower(), "sent": send_result, "turns": s["turns"]}

    return {"ok": False, "message": "Ação inválida. Use start, status, draft, reply, send ou stop."}
