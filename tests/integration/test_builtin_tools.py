"""As 6 ferramentas do MVP, exercitadas pelo executor e pelo catálogo reais."""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from rafael.core.clock import FrozenClock
from rafael.security.paths import PathGuard
from rafael.security.sessions import HumanPrincipal
from rafael.storage.database import Database
from rafael.tools.approvals import ApprovalService
from rafael.tools.audit import AuditLog
from rafael.tools.builtins.reminders import RemindersRepository
from rafael.tools.catalog import build_default_registry
from rafael.tools.executor import (
    Caller,
    ExecutionOutcome,
    ExecutionStatus,
    ToolCall,
    ToolExecutor,
)

ExecutorFactory = Callable[..., ToolExecutor]


@pytest.fixture
def files_root(tmp_path: Path) -> Path:
    root = tmp_path / "documentos"
    (root / "projetos").mkdir(parents=True)
    (root / "lista.txt").write_text("abc")
    (root / "Zeta.md").write_text("z" * 10)
    outside = tmp_path / "privado"
    outside.mkdir()
    (outside / "senhas.txt").write_text("não")
    return root


@pytest.fixture
def ex(make_executor: ExecutorFactory, files_root: Path) -> ToolExecutor:
    return make_executor(build_default_registry(),
                         paths=PathGuard({"documentos": files_root}))


async def run_approved(ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal,
                       caller: Caller, name: str, args: dict[str, Any]) -> ExecutionOutcome:
    pending = await ex.execute(ToolCall(name, args), caller)
    assert pending.status is ExecutionStatus.PENDING_APPROVAL, pending
    assert pending.approval_id
    grant = await approvals.approve(pending.approval_id, principal)
    return await ex.execute_approved(grant, principal)


# ---------------------------------------------------------------- get_system_status
async def test_system_status_has_no_personal_data(ex: ToolExecutor, caller: Caller) -> None:
    out = await ex.execute(ToolCall("get_system_status", {}), caller)
    assert out.status is ExecutionStatus.SUCCESS, out
    assert out.data is not None
    assert out.data["rafael_version"] == "0.0.test"
    assert out.data["data_disk_free_gb"] >= 0
    dump = str(out.data).lower()
    for personal in (os.environ.get("USERNAME", "\0"), os.environ.get("COMPUTERNAME", "\0"),
                     str(Path.home()).lower()):
        assert personal.lower() not in dump, (personal, out.data)


async def test_system_status_rejects_any_argument(ex: ToolExecutor, caller: Caller) -> None:
    out = await ex.execute(ToolCall("get_system_status", {"verbose": True}), caller)
    assert out.status is ExecutionStatus.INVALID


# ---------------------------------------------------------------- notas
async def test_create_note_requires_approval_then_lists(
    ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal, caller: Caller
) -> None:
    pending = await ex.execute(ToolCall("create_note", {"title": "Mercado", "body": "pão"}),
                               caller)
    assert pending.status is ExecutionStatus.PENDING_APPROVAL
    request = await approvals.get(pending.approval_id or "", user_id=principal.user_id)
    assert request.summary == 'Criar nota "Mercado" com 3 caracteres de conteúdo.'

    listed = await ex.execute(ToolCall("list_notes", {}), caller)
    assert listed.data == {"notes": [], "count": 0}

    grant = await approvals.approve(request.id, principal)
    created = await ex.execute_approved(grant, principal)
    assert created.status is ExecutionStatus.SUCCESS

    listed = await ex.execute(ToolCall("list_notes", {}), caller)
    assert listed.untrusted is True
    assert listed.data is not None
    assert [n["title"] for n in listed.data["notes"]] == ["Mercado"]


async def test_note_validation(ex: ToolExecutor, caller: Caller) -> None:
    for args in ({"title": ""}, {"title": "   "}, {"title": "x" * 201},
                 {"title": "ok", "body": "b" * 10_001}, {"title": "ok", "owner": "outro"}):
        out = await ex.execute(ToolCall("create_note", args), caller)
        assert out.status is ExecutionStatus.INVALID, args


async def test_list_notes_search_treats_wildcards_literally(
    ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal, caller: Caller
) -> None:
    for title in ("100% certo", "outra coisa", "a_b"):
        await run_approved(ex, approvals, principal, caller, "create_note", {"title": title})
    found = await ex.execute(ToolCall("list_notes", {"query": "%"}), caller)
    assert found.data is not None
    assert [n["title"] for n in found.data["notes"]] == ["100% certo"]
    found = await ex.execute(ToolCall("list_notes", {"query": "_"}), caller)
    assert found.data is not None and found.data["count"] == 1


async def test_notes_are_isolated_per_user(
    ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal, caller: Caller
) -> None:
    await run_approved(ex, approvals, principal, caller, "create_note", {"title": "minha"})
    other = Caller(session_id="chat_z", user_id="outro_usuario", authenticated=True)
    out = await ex.execute(ToolCall("list_notes", {}), other)
    assert out.data == {"notes": [], "count": 0}


async def test_note_content_never_reaches_audit(
    ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal, caller: Caller,
    audit: AuditLog,
) -> None:
    await run_approved(ex, approvals, principal, caller, "create_note",
                       {"title": "consulta médica", "body": "resultado do exame"})
    await ex.execute(ToolCall("list_notes", {}), caller)
    dump = str(await audit.recent(limit=100))
    assert "consulta médica" not in dump
    assert "resultado do exame" not in dump


# ---------------------------------------------------------------- lembretes
async def test_reminder_flow(
    ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal, caller: Caller,
    clock: FrozenClock, db: Database,
) -> None:
    due = (clock.now() + timedelta(hours=2)).isoformat()
    out = await run_approved(ex, approvals, principal, caller, "create_reminder",
                             {"text": "ligar pro dentista", "due_at": due})
    assert out.status is ExecutionStatus.SUCCESS

    listed = await ex.execute(ToolCall("list_reminders", {}), caller)
    assert listed.data is not None and listed.data["count"] == 1

    repo = RemindersRepository(db, clock)
    assert await repo.due(clock.now()) == []
    clock.advance(timedelta(hours=3))
    [due_item] = await repo.due(clock.now())
    assert await repo.mark_fired(due_item["id"]) is True
    assert await repo.mark_fired(due_item["id"]) is False
    assert (await ex.execute(ToolCall("list_reminders", {}), caller)).data == {
        "reminders": [], "count": 0}
    done = await ex.execute(ToolCall("list_reminders", {"include_done": True}), caller)
    assert done.data is not None and done.data["reminders"][0]["status"] == "fired"


@pytest.mark.parametrize(
    ("offset", "expected"),
    [(timedelta(minutes=-1), "já passou"), (timedelta(days=6 * 365), "5 anos")],
)
async def test_reminder_time_is_checked_before_asking_human(
    ex: ToolExecutor, caller: Caller, clock: FrozenClock, approvals: ApprovalService,
    principal: HumanPrincipal, offset: timedelta, expected: str,
) -> None:
    due = (clock.now() + offset).isoformat()
    out = await ex.execute(ToolCall("create_reminder", {"text": "x", "due_at": due}), caller)
    assert out.status is ExecutionStatus.INVALID
    assert out.error is not None and expected in out.error.message
    assert await approvals.list_pending(user_id=principal.user_id) == []


async def test_reminder_requires_timezone(ex: ToolExecutor, caller: Caller) -> None:
    out = await ex.execute(
        ToolCall("create_reminder", {"text": "x", "due_at": "2026-01-02T10:00:00"}), caller
    )
    assert out.status is ExecutionStatus.INVALID


async def test_reminder_that_expires_while_waiting_approval_is_not_created(
    ex: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal, caller: Caller,
    clock: FrozenClock,
) -> None:
    due = (clock.now() + timedelta(seconds=60)).isoformat()
    pending = await ex.execute(ToolCall("create_reminder", {"text": "x", "due_at": due}), caller)
    grant = await approvals.approve(pending.approval_id or "", principal)
    clock.advance(timedelta(seconds=90))
    out = await ex.execute_approved(grant, principal)
    assert out.status is ExecutionStatus.DENIED


# ---------------------------------------------------------------- list_files
async def test_list_files_lists_without_reading(ex: ToolExecutor, caller: Caller,
                                                audit: AuditLog, files_root: Path) -> None:
    out = await ex.execute(ToolCall("list_files", {"root": "documentos"}), caller)
    assert out.status is ExecutionStatus.SUCCESS and out.data is not None
    assert out.untrusted
    assert out.data["entries"] == [
        {"name": "projetos", "type": "dir"},
        {"name": "lista.txt", "type": "file", "size_bytes": 3},
        {"name": "Zeta.md", "type": "file", "size_bytes": 10},
    ]
    details = (await audit.recent(limit=1))[0]["details"]
    assert details["original_path"] == ""
    assert details["resolved_path"] == str(await asyncio.to_thread(files_root.resolve))


async def test_list_files_truncates(ex: ToolExecutor, caller: Caller) -> None:
    out = await ex.execute(ToolCall("list_files", {"root": "documentos", "limit": 1}), caller)
    assert out.data is not None
    assert out.data["truncated"] is True and len(out.data["entries"]) == 1


@pytest.mark.parametrize(
    ("args", "code"),
    [
        ({"root": "documentos", "path": "../privado"}, "path_not_allowed"),
        ({"root": "privado"}, "path_not_allowed"),
        ({"root": "documentos", "path": "C:/Windows"}, "path_not_allowed"),
        ({"root": "documentos", "path": "/etc"}, "path_not_allowed"),
        ({"root": "documentos", "path": "nao_existe"}, "not_found"),
        ({"root": "documentos", "path": "lista.txt"}, "validation_error"),
    ],
)
async def test_list_files_boundaries(ex: ToolExecutor, caller: Caller, args: dict[str, Any],
                                     code: str, audit: AuditLog) -> None:
    out = await ex.execute(ToolCall("list_files", args), caller)
    assert out.status is ExecutionStatus.ERROR
    assert out.error is not None and out.error.code == code
    assert (await audit.recent(limit=1))[0]["error_code"] == code


async def test_list_files_without_configured_roots(make_executor: ExecutorFactory,
                                                   caller: Caller) -> None:
    ex = make_executor(build_default_registry(), paths=None)
    out = await ex.execute(ToolCall("list_files", {"root": "documentos"}), caller)
    assert out.status is ExecutionStatus.ERROR
    assert out.error is not None and "RAFAEL_FILE_ROOTS" in out.error.message


@pytest.mark.skipif(sys.platform != "win32", reason="junctions só existem no Windows")
async def test_list_files_shows_links_without_following(
    ex: ToolExecutor, caller: Caller, files_root: Path
) -> None:
    import _winapi

    _winapi.CreateJunction(str(files_root.parent / "privado"), str(files_root / "atalho"))
    out = await ex.execute(ToolCall("list_files", {"root": "documentos"}), caller)
    assert out.data is not None
    assert {"name": "atalho", "type": "link"} in out.data["entries"]
    inside = await ex.execute(ToolCall("list_files", {"root": "documentos",
                                                      "path": "atalho"}), caller)
    assert inside.status is ExecutionStatus.ERROR
    assert inside.error is not None and inside.error.code == "path_not_allowed"
