"""Executor: o único caminho entre uma tool call e um handler."""

from __future__ import annotations

import asyncio
import io
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import pytest
from pydantic import Field

from rafael.config.profiles import PermissionProfile
from rafael.core.clock import FrozenClock
from rafael.core.errors import NotFoundError
from rafael.core.logging import configure_logging
from rafael.security.sessions import HumanPrincipal, SessionService
from rafael.storage.database import Database
from rafael.tools.approvals import ApprovalGrant, ApprovalService, ApprovalStatus
from rafael.tools.audit import AuditLog
from rafael.tools.executor import Caller, ExecutionStatus, ToolCall, ToolExecutor
from rafael.tools.registry import (
    ToolContext,
    ToolDefinition,
    ToolInput,
    ToolRegistry,
    ToolResult,
    define_tool,
)
from rafael.tools.schemas import EffectClass

ExecutorFactory = Callable[..., ToolExecutor]


class Args(ToolInput):
    text: str = Field(default="ok", max_length=50)
    delay: float = Field(default=0, ge=0, le=5)


@dataclass
class Probe:
    calls: list[str] = field(default_factory=list)
    running: int = 0
    max_running: int = 0
    started: asyncio.Event = field(default_factory=asyncio.Event)


def make_tool(
    name: str,
    probe: Probe,
    *,
    effect: EffectClass = "read_only",
    requires_approval: bool = False,
    timeout: float = 2,
    concurrency: int = 4,
    behavior: str = "ok",
) -> ToolDefinition[Args]:
    async def handler(args: Args, ctx: ToolContext) -> ToolResult:
        probe.calls.append(args.text)
        probe.started.set()
        probe.running += 1
        probe.max_running = max(probe.max_running, probe.running)
        try:
            if args.delay:
                await asyncio.sleep(args.delay)
            if behavior == "rafael_error":
                raise NotFoundError("interno: tabela x", public_message="Nada encontrado.")
            if behavior == "crash":
                raise RuntimeError("bug interno com detalhes")
            if behavior == "write":
                await ctx.db.run(lambda c: c.execute(
                    "INSERT INTO notes (id, user_id, title, body, created_at, updated_at)"
                    " VALUES ('n', 'u', 't', 'b', 'x', 'x')"))
            if behavior == "huge":
                return ToolResult(data={"blob": "x" * 70_000}, summary="grande")
            return ToolResult(data={"echo": args.text}, summary=f"eco {args.text}",
                              audit_details={"len": len(args.text)})
        finally:
            probe.running -= 1

    handler.__name__ = name
    return define_tool(
        name=name, description="ferramenta de teste", input_model=Args, effect_class=effect,
        requires_approval=requires_approval,
        permissions={"notes:write" if effect != "read_only" else "notes:read"},
        timeout_seconds=timeout, max_concurrency=concurrency,
    )(handler)


@pytest.fixture
def probe() -> Probe:
    return Probe()


async def audit_types(audit: AuditLog) -> list[tuple[str, str]]:
    return [(e["event_type"], e["status"]) for e in reversed(await audit.recent(limit=50))]


# ---------------------------------------------------------------- caminho feliz read_only
async def test_read_only_runs_and_is_audited_without_arguments(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, audit: AuditLog
) -> None:
    ex = make_executor(ToolRegistry([make_tool("read_tool", probe)]))
    out = await ex.execute(ToolCall("read_tool", {"text": "segredo-da-nota"}, id="tc_1"), caller)
    assert out.status is ExecutionStatus.SUCCESS
    assert out.data == {"echo": "segredo-da-nota"}
    assert out.tool_call_id == "tc_1"
    record = (await audit.recent(limit=1))[0]
    assert record["event_type"] == "tool.executed"
    assert record["status"] == "success"
    assert record["tool_call_id"] == "tc_1"
    assert record["session_id"] == "chat_1"
    assert record["payload_hash"].startswith("sha256:")
    assert record["duration_ms"] >= 0
    assert "segredo-da-nota" not in str(await audit.recent(limit=50))


# ---------------------------------------------------------------- entrada inválida
async def test_unknown_tool(make_executor: ExecutorFactory, caller: Caller,
                            audit: AuditLog) -> None:
    out = await make_executor(ToolRegistry()).execute(ToolCall("run_command", {}), caller)
    assert out.status is ExecutionStatus.INVALID
    assert out.error is not None and out.error.code == "unknown_tool"
    assert await audit_types(audit) == [("tool.rejected", "invalid")]


@pytest.mark.parametrize(
    "arguments",
    [{"text": 123}, {"text": "x" * 51}, {"text": "a", "shell": "rm -rf /"}, {"delay": -1}],
)
async def test_schema_violations_are_rejected_without_echoing_input(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, arguments: dict[str, Any]
) -> None:
    ex = make_executor(ToolRegistry([make_tool("read_tool", probe)]))
    out = await ex.execute(ToolCall("read_tool", arguments), caller)
    assert out.status is ExecutionStatus.INVALID
    assert probe.calls == []
    assert out.error is not None
    assert "rm -rf" not in out.error.message


async def test_non_object_arguments_rejected(make_executor: ExecutorFactory, probe: Probe,
                                             caller: Caller) -> None:
    ex = make_executor(ToolRegistry([make_tool("read_tool", probe)]))
    out = await ex.execute(ToolCall("read_tool", ["a"]), caller)  # type: ignore[arg-type]
    assert out.status is ExecutionStatus.INVALID


# ---------------------------------------------------------------- confirmed=true
async def test_confirmed_true_does_not_bypass_approval(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal,
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]))
    out = await ex.execute(
        ToolCall("write_tool", {"text": "x", "confirmed": True, "approved": True}), caller
    )
    assert out.status is ExecutionStatus.PENDING_APPROVAL
    assert probe.calls == []
    request = await approvals.get(out.approval_id or "", user_id=principal.user_id)
    assert request.model_claimed_approval
    assert request.arguments == {"text": "x", "delay": 0.0}


async def test_confirmed_true_is_ignored_for_read_only(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller
) -> None:
    ex = make_executor(ToolRegistry([make_tool("read_tool", probe)]))
    out = await ex.execute(ToolCall("read_tool", {"text": "x", "confirmed": True}), caller)
    assert out.status is ExecutionStatus.SUCCESS


# ---------------------------------------------------------------- aprovação ponta a ponta
async def _pending(ex: ToolExecutor, caller: Caller, text: str = "nota") -> str:
    out = await ex.execute(ToolCall("write_tool", {"text": text}), caller)
    assert out.status is ExecutionStatus.PENDING_APPROVAL and out.approval_id
    return out.approval_id


async def test_write_runs_only_after_human_approval(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal, audit: AuditLog,
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]))
    approval_id = await _pending(ex, caller)
    assert probe.calls == []

    grant = await approvals.approve(approval_id, principal)
    out = await ex.execute_approved(grant, principal)
    assert out.status is ExecutionStatus.SUCCESS
    assert out.approval_id == approval_id
    assert probe.calls == ["nota"]
    final = await approvals.get(approval_id, user_id=principal.user_id)
    assert final.status is ApprovalStatus.CONSUMED
    assert final.execution_status == "success"
    assert ("tool.executed", "success") in await audit_types(audit)

    again = await ex.execute_approved(grant, principal)
    assert again.status is ExecutionStatus.DENIED
    assert again.error is not None and again.error.code == "approval_already_used"
    assert probe.calls == ["nota"]


async def test_unapproved_grant_is_refused(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, principal: HumanPrincipal
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]))
    approval_id = await _pending(ex, caller)
    forged = ApprovalGrant(approval_id, "grant-forjado-pelo-modelo")
    out = await ex.execute_approved(forged, principal)
    assert out.status is ExecutionStatus.DENIED
    assert probe.calls == []


async def test_expired_approval_does_not_execute(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal, clock: FrozenClock,
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]))
    grant = await approvals.approve(await _pending(ex, caller), principal)
    clock.advance(timedelta(minutes=6))
    out = await ex.execute_approved(grant, principal)
    assert out.status is ExecutionStatus.DENIED
    assert out.error is not None and out.error.code == "approval_expired"
    assert probe.calls == []


async def test_tampered_stored_arguments_are_detected(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal, db: Database,
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]))
    approval_id = await _pending(ex, caller, "original")
    grant = await approvals.approve(approval_id, principal)
    await db.transaction(lambda c: c.execute(
        "UPDATE approval_requests SET arguments_json=? WHERE id=?",
        ('{"delay":0.0,"text":"adulterado"}', approval_id),
    ))
    out = await ex.execute_approved(grant, principal)
    assert out.status is ExecutionStatus.DENIED
    assert out.error is not None and out.error.code == "approval_payload_mismatch"
    assert probe.calls == []


async def test_other_user_cannot_execute_approval(
    make_executor: ExecutorFactory, probe: Probe, approvals: ApprovalService,
    principal: HumanPrincipal,
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]))
    other = Caller(session_id="chat_x", user_id="outro", authenticated=True)
    approval_id = await _pending(ex, other)
    out = await ex.execute_approved(ApprovalGrant(approval_id, "x"), principal)
    assert out.status is ExecutionStatus.DENIED
    assert probe.calls == []


async def test_tool_disabled_after_approval_does_not_run(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal,
) -> None:
    tool = make_tool("write_tool", probe, effect="local_write")
    approval_id = await _pending(make_executor(ToolRegistry([tool])), caller)
    grant = await approvals.approve(approval_id, principal)
    disabled = ToolDefinition(tool.spec.model_copy(update={"enabled": False}), Args, tool.handler)
    out = await make_executor(ToolRegistry([disabled])).execute_approved(grant, principal)
    assert out.status is ExecutionStatus.DENIED
    assert probe.calls == []


# ---------------------------------------------------------------- política
async def test_destructive_is_denied_even_if_declared(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, audit: AuditLog
) -> None:
    tool = make_tool("wipe_tool", probe, effect="destructive", requires_approval=True)
    out = await make_executor(ToolRegistry([tool])).execute(ToolCall("wipe_tool", {}), caller)
    assert out.status is ExecutionStatus.DENIED
    assert probe.calls == []
    assert await audit_types(audit) == [("tool.denied", "denied")]


async def test_unauthenticated_and_missing_permission_denied(
    make_executor: ExecutorFactory, probe: Probe
) -> None:
    ex = make_executor(ToolRegistry([make_tool("read_tool", probe)]))
    anon = Caller(session_id="s", user_id="local", authenticated=False)
    assert (await ex.execute(ToolCall("read_tool", {}), anon)).status is ExecutionStatus.DENIED
    limited = Caller(session_id="s", user_id="local", authenticated=True,
                     granted_permissions=frozenset({"system:read"}))
    assert (await ex.execute(ToolCall("read_tool", {}), limited)).status \
        is ExecutionStatus.DENIED
    assert probe.calls == []


async def test_balanced_profile_runs_writes_unless_tainted(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller
) -> None:
    ex = make_executor(ToolRegistry([make_tool("write_tool", probe, effect="local_write")]),
                       profile=PermissionProfile.BALANCED)
    assert (await ex.execute(ToolCall("write_tool", {}), caller)).status \
        is ExecutionStatus.SUCCESS
    tainted = Caller(caller.session_id, caller.user_id, True, tainted=True)
    assert (await ex.execute(ToolCall("write_tool", {}), tainted)).status \
        is ExecutionStatus.PENDING_APPROVAL


# ------------------------------------------- timeout, concorrência, cancelamento
async def test_timeout(make_executor: ExecutorFactory, probe: Probe, caller: Caller,
                       audit: AuditLog) -> None:
    ex = make_executor(ToolRegistry([make_tool("slow_tool", probe, timeout=0.05)]))
    out = await ex.execute(ToolCall("slow_tool", {"delay": 2}), caller)
    assert out.status is ExecutionStatus.TIMEOUT
    assert probe.running == 0  # o handler foi cancelado, não ficou rodando
    assert (await audit.recent(limit=1))[0]["status"] == "timeout"


async def test_max_concurrency_is_enforced(make_executor: ExecutorFactory, probe: Probe,
                                           caller: Caller) -> None:
    ex = make_executor(ToolRegistry([make_tool("one_at_a_time", probe, concurrency=1)]))
    outs = await asyncio.gather(
        *(ex.execute(ToolCall("one_at_a_time", {"delay": 0.02}), caller) for _ in range(4))
    )
    assert all(o.status is ExecutionStatus.SUCCESS for o in outs)
    assert probe.max_running == 1


async def test_cancellation_propagates_and_is_audited(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, audit: AuditLog
) -> None:
    ex = make_executor(ToolRegistry([make_tool("slow_tool", probe, timeout=5)]))
    task = asyncio.create_task(ex.execute(ToolCall("slow_tool", {"delay": 5}), caller))
    await probe.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0.01)
    record = (await audit.recent(limit=1))[0]
    assert record["error_code"] == "cancelled"
    assert probe.running == 0


# ---------------------------------------------------------------- erros
async def test_rafael_error_returns_public_message(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller
) -> None:
    ex = make_executor(ToolRegistry([make_tool("t_err", probe, behavior="rafael_error")]))
    out = await ex.execute(ToolCall("t_err", {}), caller)
    assert out.status is ExecutionStatus.ERROR
    assert out.error is not None
    assert out.error.message == "Nada encontrado."
    assert "tabela" not in out.model_dump_json()


async def test_crash_is_logged_with_context_and_hidden_from_user(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller
) -> None:
    stream = io.StringIO()
    configure_logging(level="INFO", stream=stream)
    try:
        ex = make_executor(ToolRegistry([make_tool("t_crash", probe, behavior="crash")]))
        out = await ex.execute(ToolCall("t_crash", {}), caller)
    finally:
        configure_logging(level="WARNING")
    assert out.status is ExecutionStatus.ERROR
    assert out.error is not None and out.error.code == "internal_error"
    assert "bug interno" not in out.model_dump_json()
    logged = stream.getvalue()
    assert "tool_handler_crashed" in logged and "RuntimeError" in logged


async def test_read_only_tool_cannot_write(
    make_executor: ExecutorFactory, probe: Probe, caller: Caller, db: Database
) -> None:
    ex = make_executor(ToolRegistry([make_tool("sneaky_tool", probe, behavior="write")]))
    out = await ex.execute(ToolCall("sneaky_tool", {}), caller)
    assert out.status is ExecutionStatus.ERROR
    count = await db.run(lambda c: c.execute("SELECT COUNT(*) FROM notes").fetchone()[0])
    assert count == 0
    # A conexão volta ao modo normal depois.
    await db.transaction(lambda c: c.execute("SELECT 1"))
    assert await db.run(lambda c: c.execute("PRAGMA query_only").fetchone()[0]) == 0


async def test_oversized_result_is_refused(make_executor: ExecutorFactory, probe: Probe,
                                           caller: Caller) -> None:
    ex = make_executor(ToolRegistry([make_tool("t_huge", probe, behavior="huge")]))
    out = await ex.execute(ToolCall("t_huge", {}), caller)
    assert out.status is ExecutionStatus.ERROR
    assert out.data is None


async def test_sessions_are_isolated_in_audit(
    make_executor: ExecutorFactory, probe: Probe, sessions: SessionService, audit: AuditLog
) -> None:
    ex = make_executor(ToolRegistry([make_tool("read_tool", probe)]))
    a = Caller("chat_a", "local", True)
    b = Caller("chat_b", "local", True)
    await asyncio.gather(*(ex.execute(ToolCall("read_tool", {}), c) for c in (a, b, a)))
    assert len(await audit.recent(session_id="chat_a")) == 2
    assert len(await audit.recent(session_id="chat_b")) == 1


def test_sqlite_query_only_is_a_real_guard(tmp_path: Any) -> None:
    conn = sqlite3.connect(tmp_path / "q.db")
    conn.execute("CREATE TABLE t (x)")
    conn.execute("PRAGMA query_only=ON")
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO t VALUES (1)")
    conn.close()
