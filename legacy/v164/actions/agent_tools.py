"""Ferramentas do Rafael autônomo: memória curada, skills aprendidas e tarefas agendadas.

``autonomous_goal`` é executada pelo tool_router (precisa do JarvisLive para rodar o
objetivo em segundo plano); as outras três ficam aqui.
"""
from __future__ import annotations

from typing import Any

from core.autonomy import Notes, Scheduler, Skills, describe_schedule

_NOTES = Notes()
_SKILLS = Skills()
_SCHEDULER = Scheduler()


def set_stores(notes: Notes | None = None, skills: Skills | None = None, scheduler: Scheduler | None = None) -> None:
    """Troca os armazenamentos (testes)."""
    global _NOTES, _SKILLS, _SCHEDULER
    _NOTES = notes or Notes()
    _SKILLS = skills or Skills()
    _SCHEDULER = scheduler or Scheduler()


def notes() -> Notes:
    return _NOTES


def skills() -> Skills:
    return _SKILLS


def scheduler() -> Scheduler:
    return _SCHEDULER


def agent_memory(parameters: dict | None = None, player=None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "remember").strip().lower()
    kind = str(p.get("kind") or "memory").strip().lower()
    if kind not in {"memory", "user"}:
        kind = "memory"
    if action == "list":
        return {"ok": True, "user": _NOTES.list("user"), "memory": _NOTES.list("memory")}
    if action == "forget":
        return _NOTES.remove(kind, str(p.get("text") or ""))
    result = _NOTES.add(kind, str(p.get("text") or ""))
    if result.get("ok") and not result.get("duplicate") and player:
        player.write_log(f"SYS: anotei na memória ({'sobre você' if kind == 'user' else 'aprendizado'}): {p.get('text')}")
    return result


def agent_skills(parameters: dict | None = None, player=None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "list").strip().lower()
    if action == "save":
        result = _SKILLS.save(str(p.get("name") or ""), str(p.get("description") or ""), str(p.get("steps") or ""))
        if result.get("ok") and player:
            player.write_log(f"SYS: aprendi uma skill nova: {result['name']}")
        return result
    if action == "read":
        return _SKILLS.read(str(p.get("name") or ""))
    if action == "delete":
        return _SKILLS.delete(str(p.get("name") or ""))
    return {"ok": True, "skills": _SKILLS.list()}


def scheduled_task(parameters: dict | None = None, player=None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "list").strip().lower()
    if action == "add":
        result = _SCHEDULER.add(str(p.get("prompt") or ""), str(p.get("when") or ""))
        if result.get("ok") and player:
            player.write_log(f"SYS: {result['message']}")
        return result
    if action == "remove":
        return _SCHEDULER.remove(str(p.get("id") or ""))
    tasks = [{"id": task["id"], "prompt": task["prompt"], "quando": describe_schedule(task["schedule"]),
              "proxima": task["next_run"].replace("T", " "), "ultimo_resultado": task.get("last_result", "")}
             for task in _SCHEDULER.list()]
    return {"ok": True, "tasks": tasks}


DECLARATIONS = [
    {"name": "agent_memory",
     "description": "Memória de longo prazo do Rafael. remember anota um fato durável (kind=user sobre o usuário, "
                    "kind=memory aprendizado sobre como fazer as coisas); list mostra; forget apaga pelo texto. "
                    "Nunca anote senhas, chaves ou dados sensíveis.",
     "parameters": {"type": "OBJECT", "properties": {
         "action": {"type": "STRING", "description": "remember | list | forget"},
         "kind": {"type": "STRING", "description": "user | memory"},
         "text": {"type": "STRING", "description": "Fato curto a anotar ou trecho a apagar"}},
         "required": ["action"]}},
    {"name": "agent_skills",
     "description": "Skills aprendidas pelo Rafael (procedimentos reutilizáveis). save grava um passo a passo depois "
                    "de resolver uma tarefa difícil; list mostra; read carrega antes de repetir a tarefa; delete apaga.",
     "parameters": {"type": "OBJECT", "properties": {
         "action": {"type": "STRING", "description": "save | list | read | delete"},
         "name": {"type": "STRING", "description": "Nome curto da skill"},
         "description": {"type": "STRING", "description": "Quando usar (uma frase)"},
         "steps": {"type": "STRING", "description": "Passo a passo (markdown)"}},
         "required": ["action"]}},
    {"name": "scheduled_task",
     "description": "Tarefas que o Rafael executa sozinho em horários (enquanto estiver aberto). add com prompt (o que "
                    "fazer) e when ('todo dia às 8h', 'dias úteis 07:30', 'toda segunda às 9', 'a cada 60 minutos') "
                    "pede aprovação; list mostra; remove com id.",
     "parameters": {"type": "OBJECT", "properties": {
         "action": {"type": "STRING", "description": "add | list | remove"},
         "prompt": {"type": "STRING", "description": "O que fazer, em linguagem natural"},
         "when": {"type": "STRING", "description": "Quando repetir"},
         "id": {"type": "STRING", "description": "id da tarefa (remove)"}},
         "required": ["action"]}},
    {"name": "autonomous_goal",
     "description": "Executa um objetivo de várias etapas em segundo plano, de forma autônoma (planeja, usa as "
                    "ferramentas, confere e relata). Use para tarefas longas; o usuário recebe o relatório ao final. "
                    "list mostra o diário de objetivos; resume retoma os que ficaram pela metade quando o Rafael fechou.",
     "parameters": {"type": "OBJECT", "properties": {
         "action": {"type": "STRING", "description": "start (padrão) | list | resume"},
         "goal": {"type": "STRING", "description": "Objetivo completo, com o resultado esperado (start)"}},
         "required": []}},
]
