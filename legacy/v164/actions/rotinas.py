"""Ferramenta de rotinas: listar, criar, apagar e disparar sequências de ferramentas."""
from __future__ import annotations

from typing import Any, Callable

from core.routines import routines

_LAUNCHER: Callable[[str], bool] | None = None


def set_launcher(launcher: Callable[[str], bool] | None) -> None:
    """O Rafael registra aqui como iniciar uma rotina no laço principal (onde a aprovação funciona)."""
    global _LAUNCHER
    _LAUNCHER = launcher


def rotinas(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "list").strip().lower()
    book = routines()
    if action == "list":
        rows = book.list()
        return {"ok": True, "routines": rows, "message": f"{len(rows)} rotina(s)." if rows else "Nenhuma rotina ainda."}
    if action == "add":
        return book.add(str(p.get("name") or ""), p.get("steps"), p.get("phrases"), str(p.get("at") or ""), p.get("days"))
    if action == "remove":
        return book.remove(str(p.get("name") or ""))
    if action == "run":
        name = str(p.get("name") or "")
        if book.get(name) is None:
            return {"ok": False, "message": "Rotina não encontrada. Use action=list."}
        if _LAUNCHER is None or not _LAUNCHER(name):
            return {"ok": False, "message": "Rotinas só rodam com o Rafael aberto."}
        return {"ok": True, "message": f"Rotina '{name}' iniciada. Cada passo sensível ainda pede sua aprovação."}
    return {"ok": False, "message": "Ação inválida. Veja a descrição de rotinas."}


DECLARATION = {
    "name": "rotinas",
    "description": "Rotinas = sequências de ferramentas que rodam por nome, frase ou horário (ex.: modo estudo). "
                   "list = ver rotinas. add = criar (name, steps = lista de {tool, args} com até 10 passos, phrases = "
                   "frases que disparam, at = HH:MM opcional, days = dias 0 segunda a 6 domingo opcional); pede "
                   "aprovação. remove = apagar (name). run = rodar agora (name). Passos sensíveis pedem aprovação "
                   "a cada execução.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "list | add | remove | run"},
        "name": {"type": "STRING", "description": "Nome da rotina"},
        "steps": {"type": "ARRAY", "description": "add: passos [{tool, args}]", "items": {"type": "OBJECT", "properties": {
            "tool": {"type": "STRING", "description": "Nome da ferramenta"},
            "args": {"type": "OBJECT", "description": "Argumentos da ferramenta"}}}},
        "phrases": {"type": "ARRAY", "description": "add: frases que disparam a rotina", "items": {"type": "STRING"}},
        "at": {"type": "STRING", "description": "add: horário diário HH:MM"},
        "days": {"type": "ARRAY", "description": "add: dias da semana 0-6", "items": {"type": "INTEGER"}}},
        "required": ["action"]},
}
