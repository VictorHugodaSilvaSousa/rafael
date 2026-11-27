"""Memória: controle pelo usuário, privacidade, retenção, injeção limitada e histórico."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from rafael.core.clock import FrozenClock
from rafael.core.errors import InputValidationError, NotFoundError
from rafael.core.events import EventBus
from rafael.core.supervisor import TaskSupervisor
from rafael.llm.base import ChatMessage, LLMResponse, ToolCallRequest
from rafael.memory.context import MAX_INJECTED_CHARS, MemoryContext
from rafael.memory.models import MAX_MEMORIES_PER_USER, MemoryCategory, MemorySettings
from rafael.memory.repository import ChatHistoryRepository, MemoryRepository
from rafael.memory.retention import RetentionJob
from rafael.security.sessions import HumanPrincipal
from rafael.services.chat import ChatPreferences, ChatService
from rafael.storage.database import Database
from rafael.tools.approvals import ApprovalService
from rafael.tools.catalog import build_default_registry
from rafael.tools.executor import Caller, ExecutionStatus, ToolCall, ToolExecutor
from rafael.tools.schemas import ToolSpec

ExecutorFactory = Callable[..., ToolExecutor]
U = "local"


@pytest.fixture
def repo(db: Database, clock: FrozenClock) -> MemoryRepository:
    return MemoryRepository(db, clock)


async def enable(repo: MemoryRepository, **kw: Any) -> None:
    await repo.update_settings(U, MemorySettings(enabled=True, **kw), actor="test")


# ---------------------------------------------------------------- repositório
async def test_disabled_by_default(repo: MemoryRepository) -> None:
    assert await repo.get_settings(U) == MemorySettings(enabled=False)


async def test_add_list_delete(repo: MemoryRepository) -> None:
    a = await repo.add(U, MemoryCategory.PREFERENCE, "Prefiro respostas curtas",
                       source="user", actor="user:s")
    await repo.add(U, MemoryCategory.PERSON, "Minha irmã é a Ana", source="user", actor="user:s")
    assert [m.category for m in await repo.list_items(U, category=MemoryCategory.PERSON)] == [
        MemoryCategory.PERSON]
    assert len(await repo.list_items(U)) == 2
    await repo.delete(U, a.id, actor="user:s")
    assert len(await repo.list_items(U)) == 1
    with pytest.raises(NotFoundError):
        await repo.delete(U, a.id, actor="user:s")


async def test_duplicates_are_merged(repo: MemoryRepository, clock: FrozenClock) -> None:
    first = await repo.add(U, MemoryCategory.FACT, "Moro em Recife", source="user", actor="u")
    clock.advance(timedelta(days=1))
    again = await repo.add(U, MemoryCategory.FACT, "  moro em   recife ", source="assistant",
                           actor="a")
    assert again.id == first.id
    assert again.updated_at > first.updated_at
    assert len(await repo.list_items(U)) == 1


async def test_users_are_isolated(repo: MemoryRepository) -> None:
    item = await repo.add(U, MemoryCategory.FACT, "segredo do local", source="user", actor="u")
    assert await repo.list_items("outro") == []
    with pytest.raises(NotFoundError):
        await repo.delete("outro", item.id, actor="x")


async def test_secrets_refused_and_not_stored(repo: MemoryRepository) -> None:
    with pytest.raises(InputValidationError):
        await repo.add(U, MemoryCategory.OTHER, "senha: 123abc", source="user", actor="u")
    assert await repo.list_items(U) == []


async def test_per_user_limit(repo: MemoryRepository) -> None:
    for i in range(MAX_MEMORIES_PER_USER):
        await repo.add(U, MemoryCategory.OTHER, f"item {i}", source="user", actor="u")
    with pytest.raises(InputValidationError, match="limite"):
        await repo.add(U, MemoryCategory.OTHER, "um a mais", source="user", actor="u")


async def test_history_never_contains_content(repo: MemoryRepository, db: Database) -> None:
    item = await repo.add(U, MemoryCategory.PERSON, "Conteúdo muito pessoal", source="user",
                          actor="user:s1")
    await repo.delete(U, item.id, actor="user:s1")
    await repo.update_settings(U, MemorySettings(enabled=True), actor="user:s1")
    actions = [h.action for h in await repo.history(U)]
    assert actions == ["settings_changed", "deleted", "created"]
    dump = "\n".join(await db.run(lambda c: list(c.iterdump())))
    assert "Conteúdo muito pessoal" not in dump  # apagar remove de verdade


async def test_export(repo: MemoryRepository) -> None:
    await enable(repo, retention_days=30)
    await repo.add(U, MemoryCategory.ROUTINE, "Academia às terças", source="user", actor="u")
    data = await repo.export(U, actor="user:s")
    assert data["format"] == "rafael.memory.v1"
    assert data["settings"] == {"enabled": True, "retention_days": 30, "allow_remote": False}
    assert [m["content"] for m in data["memories"]] == ["Academia às terças"]
    assert (await repo.history(U, limit=1))[0].action == "exported"


async def test_delete_all(repo: MemoryRepository) -> None:
    for text in ("a1", "b2", "c3"):
        await repo.add(U, MemoryCategory.OTHER, text, source="user", actor="u")
    assert await repo.delete_all(U, actor="user:s") == 3
    assert await repo.list_items(U) == []


async def test_interrupted_write_leaves_nothing(repo: MemoryRepository, db: Database) -> None:
    def broken(conn: Any) -> None:
        conn.execute("INSERT INTO memories (id, user_id, category, content, content_fp, source,"
                     " created_at, updated_at) VALUES ('mem_x', 'local', 'fact', 'meio', 'fp',"
                     " 'user', 't', 't')")
        raise RuntimeError("queda no meio da escrita")

    with pytest.raises(RuntimeError):
        await db.transaction(broken)
    assert await repo.list_items(U) == []


# ---------------------------------------------------------------- retenção
async def test_retention_purges_old_memories_and_chats(
    db: Database, clock: FrozenClock, repo: MemoryRepository
) -> None:
    await enable(repo, retention_days=30)
    await repo.add(U, MemoryCategory.FACT, "antigo", source="user", actor="u")
    history = ChatHistoryRepository(db, clock)
    await history.append(U, "s1", "user", "conversa antiga")
    clock.advance(timedelta(days=31))
    await repo.add(U, MemoryCategory.FACT, "recente", source="user", actor="u")
    await history.append(U, "s1", "user", "conversa nova")

    job = RetentionJob(db=db, clock=clock, supervisor=TaskSupervisor(), chat_retention_days=30)
    assert await job.run_once() == {"memories": 1, "chat_messages": 1}
    assert [m.content for m in await repo.list_items(U)] == ["recente"]
    assert [m["content"] for m in await history.recent(U, "s1", limit=10)] == ["conversa nova"]
    assert (await repo.history(U, limit=1))[0].action == "expired"


# ---------------------------------------------------------------- contexto do turno
async def test_context_respects_switches(repo: MemoryRepository) -> None:
    await repo.add(U, MemoryCategory.PREFERENCE, "Prefiro respostas curtas", source="user",
                   actor="u")
    local = MemoryContext(repo, provider_is_remote=False)
    remote = MemoryContext(repo, provider_is_remote=True)

    off = await local.for_turn(U, use_memory=True)
    assert off.message is None and not off.tools_allowed

    await enable(repo)
    on = await local.for_turn(U, use_memory=True)
    assert on.message is not None and on.tools_allowed and on.injected == 1
    assert "<<untrusted_data" in on.message.content
    assert (await local.for_turn(U, use_memory=False)).message is None

    blocked = await remote.for_turn(U, use_memory=True)
    assert blocked.message is None and not blocked.tools_allowed
    await enable(repo, allow_remote=True)
    assert (await remote.for_turn(U, use_memory=True)).message is not None


async def test_injection_is_limited(repo: MemoryRepository) -> None:
    await enable(repo)
    for i in range(30):
        await repo.add(U, MemoryCategory.OTHER, f"memória número {i} " + "x" * 150,
                       source="user", actor="u")
    turn = await MemoryContext(repo, provider_is_remote=False).for_turn(U, use_memory=True)
    assert turn.message is not None
    assert turn.injected <= 20
    assert len(turn.message.content) < MAX_INJECTED_CHARS + 400


# ---------------------------------------------------------------- chat com memória
class Scripted:
    name = "scripted"

    def __init__(self, *steps: LLMResponse) -> None:
        self.steps = list(steps)
        self.seen: list[list[ChatMessage]] = []
        self.tools_seen: list[set[str]] = []

    async def complete(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> LLMResponse:
        self.seen.append(list(messages))
        self.tools_seen.append({t.name for t in tools})
        return self.steps.pop(0) if self.steps else LLMResponse(text="ok")


def chat_service(executor: ToolExecutor, provider: Scripted, clock: FrozenClock,
                 repo: MemoryRepository, db: Database, *, remote: bool = False) -> ChatService:
    return ChatService(
        provider=provider, executor=executor, registry=build_default_registry(),
        events=EventBus(clock), clock=clock, max_steps=4, llm_timeout_seconds=5,
        memory=MemoryContext(repo, provider_is_remote=remote),
        history=ChatHistoryRepository(db, clock),
    )


async def test_disabled_memory_is_not_sent_and_tools_hidden(
    make_executor: ExecutorFactory, clock: FrozenClock, repo: MemoryRepository, db: Database
) -> None:
    await repo.add(U, MemoryCategory.FACT, "Dado pessoal que não deve sair", source="user",
                   actor="u")
    provider = Scripted(LLMResponse(tool_calls=(
        ToolCallRequest(id="c1", name="list_memories", arguments={}),)))
    result = await chat_service(make_executor(build_default_registry()), provider, clock,
                                repo, db).handle(user_id=U, session_id="s1", message="oi")
    sent = "\n".join(m.content for m in provider.seen[0])
    assert "Dado pessoal" not in sent
    assert not provider.tools_seen[0] & {"remember", "list_memories", "forget_memory"}
    # Mesmo pedindo a ferramenta oculta, ela não executa.
    assert result.tool_calls[0].status is ExecutionStatus.INVALID
    assert "Dado pessoal" not in "\n".join(m.content for m in provider.seen[1])


async def test_enabled_memory_is_injected_and_reported(
    make_executor: ExecutorFactory, clock: FrozenClock, repo: MemoryRepository, db: Database
) -> None:
    await enable(repo)
    await repo.add(U, MemoryCategory.PREFERENCE, "Me chame de Vic", source="user", actor="u")
    provider = Scripted(LLMResponse(text="Oi, Vic!"))
    result = await chat_service(make_executor(build_default_registry()), provider, clock,
                                repo, db).handle(user_id=U, session_id="s1", message="oi")
    assert result.memories_used == 1
    assert "Me chame de Vic" in "\n".join(m.content for m in provider.seen[0])
    assert {"remember", "list_memories"} <= provider.tools_seen[0]


async def test_remote_provider_gets_no_memory_without_permission(
    make_executor: ExecutorFactory, clock: FrozenClock, repo: MemoryRepository, db: Database
) -> None:
    await enable(repo)
    await repo.add(U, MemoryCategory.FACT, "Endereço da minha casa", source="user", actor="u")
    provider = Scripted(LLMResponse(text="ok"))
    await chat_service(make_executor(build_default_registry()), provider, clock, repo, db,
                       remote=True).handle(user_id=U, session_id="s1", message="oi")
    assert "Endereço" not in "\n".join(m.content for m in provider.seen[0])


async def test_per_turn_opt_out(make_executor: ExecutorFactory, clock: FrozenClock,
                                repo: MemoryRepository, db: Database) -> None:
    await enable(repo)
    await repo.add(U, MemoryCategory.FACT, "Algo lembrado", source="user", actor="u")
    provider = Scripted(LLMResponse(text="ok"))
    result = await chat_service(make_executor(build_default_registry()), provider, clock, repo,
                                db).handle(user_id=U, session_id="s1", message="oi",
                                           preferences=ChatPreferences(use_memory=False))
    assert result.memories_used == 0


async def test_history_survives_restart(make_executor: ExecutorFactory, clock: FrozenClock,
                                        repo: MemoryRepository, db: Database) -> None:
    first = Scripted(LLMResponse(text="Prazer!"))
    await chat_service(make_executor(build_default_registry()), first, clock, repo, db).handle(
        user_id=U, session_id="s1", message="meu nome é Victor")
    second = Scripted(LLMResponse(text="Victor"))  # nova instância = Rafael reiniciado
    await chat_service(make_executor(build_default_registry()), second, clock, repo, db).handle(
        user_id=U, session_id="s1", message="qual meu nome?")
    contents = [m.content for m in second.seen[0]]
    assert "meu nome é Victor" in contents and "Prazer!" in contents
    sessions = await ChatHistoryRepository(db, clock).sessions(U)
    assert sessions[0]["session_id"] == "s1" and sessions[0]["messages"] == 4


# ---------------------------------------------------------------- ferramentas
async def test_remember_tool_needs_approval_and_respects_switch(
    make_executor: ExecutorFactory, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal, repo: MemoryRepository,
) -> None:
    ex = make_executor(build_default_registry())
    pending = await ex.execute(ToolCall("remember", {"content": "Gosto de jazz",
                                                     "category": "preference"}), caller)
    assert pending.status is ExecutionStatus.PENDING_APPROVAL
    grant = await approvals.approve(pending.approval_id or "", principal)
    off = await ex.execute_approved(grant, principal)
    assert off.status is ExecutionStatus.ERROR  # memória desligada
    assert await repo.list_items(U) == []

    await enable(repo)
    pending = await ex.execute(ToolCall("remember", {"content": "Gosto de jazz"}), caller)
    grant = await approvals.approve(pending.approval_id or "", principal)
    assert (await ex.execute_approved(grant, principal)).status is ExecutionStatus.SUCCESS
    assert [m.content for m in await repo.list_items(U)] == ["Gosto de jazz"]


async def test_remember_refuses_secret_before_asking_human(
    make_executor: ExecutorFactory, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal,
) -> None:
    ex = make_executor(build_default_registry())
    out = await ex.execute(ToolCall("remember", {"content": "senha: 1234"}), caller)
    assert out.status is ExecutionStatus.INVALID
    assert await approvals.list_pending(user_id=principal.user_id) == []


async def test_forget_and_list_tools(make_executor: ExecutorFactory, caller: Caller,
                                     approvals: ApprovalService, principal: HumanPrincipal,
                                     repo: MemoryRepository) -> None:
    await enable(repo)
    item = await repo.add(U, MemoryCategory.FACT, "Para esquecer", source="user", actor="u")
    ex = make_executor(build_default_registry())
    listed = await ex.execute(ToolCall("list_memories", {}), caller)
    assert listed.untrusted and listed.data is not None and listed.data["count"] == 1
    pending = await ex.execute(ToolCall("forget_memory", {"memory_id": item.id}), caller)
    assert pending.status is ExecutionStatus.PENDING_APPROVAL
    grant = await approvals.approve(pending.approval_id or "", principal)
    assert (await ex.execute_approved(grant, principal)).status is ExecutionStatus.SUCCESS
    assert await repo.list_items(U) == []


async def test_concurrent_adds_are_consistent(repo: MemoryRepository) -> None:
    await asyncio.gather(*(repo.add(U, MemoryCategory.OTHER, f"item {i % 5}", source="user",
                                    actor="u") for i in range(25)))
    assert len(await repo.list_items(U)) == 5
