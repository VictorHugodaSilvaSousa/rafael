"""Ferramenta mente: ver e ajustar o jeito de pensar do Rafael (modo, princípios, modelo) e pedir uma reflexão."""
from __future__ import annotations

from typing import Any

from core.mind import evidence_from_memory, mind


def mente(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "status").strip().lower()
    brain = mind()
    if action == "status":
        state = brain.state()
        return {"ok": True, **state, "message": f"Modo {state['mode']}, {len(state['principles'])} princípio(s), "
                                               f"modelo dos objetivos: {state['model'] or 'padrão'}."}
    if action == "set_mode":
        return brain.set_mode(str(p.get("mode") or ""))
    if action == "add":
        return brain.add_principle(str(p.get("text") or ""))
    if action == "remove":
        return brain.remove_principle(p.get("text") or p.get("index") or "")
    if action == "set_model":
        return brain.set_model(str(p.get("model") or ""))
    if action == "reflect":
        return brain.reflect(evidence_from_memory())
    if action == "adopt":
        return brain.adopt_pending()
    return {"ok": False, "message": "action: status, set_mode, add, remove, set_model, reflect ou adopt."}


DECLARATION = {
    "name": "mente",
    "description": "Ajusta como o Rafael pensa: modo (rapido/equilibrado/profundo), princípios permanentes e modelo. "
                   "Mudar exige aprovação. reflect propõe melhorias.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | set_mode | add | remove | set_model | reflect | adopt"},
        "mode": {"type": "STRING"}, "text": {"type": "STRING"}, "model": {"type": "STRING"}},
        "required": ["action"]},
}
