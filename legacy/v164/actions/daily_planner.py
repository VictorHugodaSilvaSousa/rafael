"""Planejador diário local e leve do Rafael.

O módulo é deliberadamente síncrono, sem threads, timers ou serviços residentes.
Ele guarda apenas tarefas e sessões autorizadas pelo usuário em JSON local.
Operações destrutivas (remoção de tarefa e limpeza de histórico) exigem
``confirmed=True``. Datas devem chegar já normalizadas pelo dispatcher/modelo em
ISO 8601: ``YYYY-MM-DD`` ou ``YYYY-MM-DD HH:MM``.
"""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_STATE = _ROOT / "memory" / "daily_planner.json"
_MAX_TASKS = 500
_MAX_HISTORY = 100


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def _stamp(value: datetime | None = None) -> str:
    return (value or _now()).isoformat(sep=" ")


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_STATE.read_text(encoding="utf-8")) if _STATE.exists() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save(data: dict[str, Any]) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="daily_planner_", suffix=".tmp", dir=_STATE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, _STATE)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def _clean(value: Any, limit: int = 240) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _parse_due(value: Any) -> datetime | None:
    text = _clean(value, 32)
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _task_view(task: dict[str, Any]) -> dict[str, Any]:
    item = dict(task)
    due = _parse_due(item.get("due"))
    item["overdue"] = bool(due and due < _now() and item.get("status") != "done")
    return item


def _get_tasks(data: dict[str, Any]) -> list[dict[str, Any]]:
    tasks = data.get("tasks", [])
    if not isinstance(tasks, list):
        return []
    return [x for x in tasks if isinstance(x, dict)]


def _find_task(tasks: list[dict[str, Any]], task_id: str) -> dict[str, Any] | None:
    wanted = _clean(task_id, 80)
    if not wanted:
        return None
    return next((task for task in tasks if str(task.get("id")) == wanted), None)


def _summary(tasks: list[dict[str, Any]], now: datetime | None = None) -> dict[str, int]:
    today = (now or _now()).date()
    done = [task for task in tasks if task.get("status") == "done"]
    due_today = []
    overdue = []
    for task in tasks:
        if task.get("status") == "done":
            continue
        due = _parse_due(task.get("due"))
        if due and due.date() == today:
            due_today.append(task)
        if due and due < (now or _now()):
            overdue.append(task)
    return {"total": len(tasks), "pending": len(tasks) - len(done), "done": len(done), "due_today": len(due_today), "overdue": len(overdue)}


def _plan_text(tasks: list[dict[str, Any]], goal: str = "") -> dict[str, Any]:
    ordered = sorted(
        [task for task in tasks if task.get("status") != "done"],
        key=lambda task: (str(task.get("due") or "9999-12-31"), int(task.get("priority", 3) or 3), str(task.get("created_at", ""))),
    )
    return {
        "goal": _clean(goal, 200),
        "date": _now().date().isoformat(),
        "steps": [
            {"order": index, "task_id": task.get("id"), "title": task.get("title"), "context": task.get("context"), "duration_minutes": task.get("duration_minutes", 25)}
            for index, task in enumerate(ordered[:20], start=1)
        ],
        "summary": _summary(tasks),
        "preview_only": True,
        "message": "Plano gerado em prévia; nenhuma tarefa, arquivo ou notificação foi alterada.",
    }


def daily_planner(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    """Execute uma ação curta do planejador, sem iniciar background workers."""
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 40).lower()
    data = _load()
    tasks = _get_tasks(data)
    data.setdefault("tasks", tasks)
    data.setdefault("sessions", [])
    data.setdefault("active_session", None)

    if action in {"status", "plan_day", "plan", "daily_brief"}:
        goal = args.get("goal", "")
        result = _plan_text(tasks, goal) if action != "status" else {"summary": _summary(tasks), "active_session": data.get("active_session"), "local_only": True}
        return {"ok": True, "action": action, **result}

    if action in {"list_tasks", "tasks"}:
        context = _clean(args.get("context", ""), 50).lower()
        status = _clean(args.get("status", "pending"), 20).lower()
        visible = [task for task in tasks if (not context or str(task.get("context", "")).lower() == context) and (status in {"all", "todos"} or task.get("status", "pending") == status)]
        return {"ok": True, "tasks": [_task_view(task) for task in visible[:100]], "summary": _summary(tasks), "local_only": True}

    if action in {"add_task", "task_add"}:
        title = _clean(args.get("title") or args.get("task"), 240)
        if not title:
            return {"ok": False, "message": "Informe o título da tarefa."}
        due_text = _clean(args.get("due", ""), 32)
        if due_text and _parse_due(due_text) is None:
            return {"ok": False, "message": "Use due no formato YYYY-MM-DD HH:MM ou YYYY-MM-DD."}
        if len(tasks) >= _MAX_TASKS:
            return {"ok": False, "message": "O limite local de tarefas foi atingido; conclua ou remova tarefas antigas."}
        task = {
            "id": uuid.uuid4().hex[:10],
            "title": title,
            "context": _clean(args.get("context", "general"), 40).lower() or "general",
            "due": due_text or None,
            "priority": max(1, min(5, int(args.get("priority", 3) or 3))),
            "duration_minutes": max(5, min(480, int(args.get("duration_minutes", 25) or 25))),
            "status": "pending",
            "created_at": _stamp(),
            "notes": _clean(args.get("notes", ""), 400),
        }
        tasks.append(task)
        data["tasks"] = tasks
        _save(data)
        return {"ok": True, "task": task, "message": "Tarefa salva localmente."}

    if action in {"complete_task", "done"}:
        task = _find_task(tasks, args.get("task_id", ""))
        if task is None:
            return {"ok": False, "message": "Não encontrei a tarefa. Informe task_id."}
        task["status"] = "done"
        task["completed_at"] = _stamp()
        _save(data)
        return {"ok": True, "task": task, "message": "Tarefa marcada como concluída."}

    if action in {"remove_task", "delete_task"}:
        if not bool(args.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": "Remover uma tarefa exige confirmed=true."}
        wanted = _clean(args.get("task_id", ""), 80)
        before = len(tasks)
        data["tasks"] = [task for task in tasks if str(task.get("id")) != wanted]
        if len(data["tasks"]) == before:
            return {"ok": False, "message": "Tarefa não encontrada; nada foi removido."}
        _save(data)
        return {"ok": True, "removed": wanted, "message": "Tarefa removida."}

    if action in {"start_session", "study_session", "start"}:
        if data.get("active_session"):
            return {"ok": False, "message": "Já existe uma sessão ativa. Finalize-a antes de iniciar outra.", "active_session": data["active_session"]}
        goal = _clean(args.get("goal") or args.get("topic") or "Sessão de foco", 240)
        session = {"id": uuid.uuid4().hex[:10], "goal": goal, "context": _clean(args.get("context", "general"), 40).lower() or "general", "started_at": _stamp(), "notes": []}
        data["active_session"] = session
        _save(data)
        return {"ok": True, "session": session, "message": "Sessão iniciada. Nenhum monitoramento contínuo foi ativado."}

    if action in {"session_note", "add_session_note"}:
        session = data.get("active_session")
        if not isinstance(session, dict):
            return {"ok": False, "message": "Não há sessão ativa."}
        note = _clean(args.get("notes") or args.get("text"), 500)
        if not note:
            return {"ok": False, "message": "Informe a anotação."}
        session.setdefault("notes", []).append({"at": _stamp(), "text": note})
        session["notes"] = session["notes"][-30:]
        _save(data)
        return {"ok": True, "session": session}

    if action in {"end_session", "finish_session", "stop"}:
        session = data.get("active_session")
        if not isinstance(session, dict):
            return {"ok": False, "message": "Não há sessão ativa."}
        session["ended_at"] = _stamp()
        session["closing_note"] = _clean(args.get("notes") or args.get("summary"), 500)
        data.setdefault("sessions", []).append(session)
        data["sessions"] = data["sessions"][-_MAX_HISTORY:]
        data["active_session"] = None
        _save(data)
        return {"ok": True, "session": session, "message": "Sessão encerrada e salva localmente."}

    if action in {"prepare_study_day", "workflow_preview"}:
        goal = _clean(args.get("goal") or "Sessão de estudos", 200)
        context = _clean(args.get("context") or "study", 40).lower()
        plan = [
            {"step": 1, "action": "start_session", "goal": goal, "context": context},
            {"step": 2, "action": "work_mode", "mode": "study", "requires_confirmation": True},
            {"step": 3, "action": "select_material", "requires_user_path": True},
            {"step": 4, "action": "quiz_adaptive", "requires_confirmation": False},
        ]
        return {"ok": True, "preview_only": True, "workflow": plan, "message": "Prévia pronta. Nenhuma etapa foi executada automaticamente."}

    if action in {"clear_history", "purge"}:
        if not bool(args.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": "Limpar o histórico local exige confirmed=true."}
        data["sessions"] = []
        _save(data)
        return {"ok": True, "message": "Histórico de sessões removido; as tarefas foram preservadas."}

    return {"ok": False, "message": "Ação inválida. Use status, plan_day, add_task, list_tasks, complete_task, remove_task, start_session, end_session ou prepare_study_day."}


__all__ = ["daily_planner"]
