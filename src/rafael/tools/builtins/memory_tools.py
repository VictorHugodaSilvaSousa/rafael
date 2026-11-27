"""Memória pelo chat: ``remember``, ``list_memories`` e ``forget_memory``.

Só são oferecidas ao modelo quando a memória está ligada (e, para provider remoto, quando o
usuário permitiu). Mesmo assim, cada handler confere a configuração de novo.
"""

from __future__ import annotations

from pydantic import Field

from rafael.core.clock import Clock
from rafael.core.errors import InputValidationError
from rafael.memory.models import CATEGORY_LABELS, MAX_MEMORY_CHARS, MemoryCategory
from rafael.memory.privacy import sanitize_memory_text
from rafael.memory.repository import MemoryRepository
from rafael.tools.registry import ToolContext, ToolInput, ToolResult, define_tool

MEMORY_TOOL_NAMES = frozenset({"remember", "list_memories", "forget_memory"})


async def _require_enabled(repo: MemoryRepository, user_id: str) -> None:
    if not (await repo.get_settings(user_id)).enabled:
        raise InputValidationError("memória desligada",
                                   public_message="A memória está desligada (painel > Memória).")


class RememberInput(ToolInput):
    content: str = Field(min_length=1, max_length=MAX_MEMORY_CHARS,
                         description="O que lembrar, em uma frase curta")
    category: MemoryCategory = Field(default=MemoryCategory.OTHER,
                                     description="preference, fact, person, routine ou other")


class ListMemoriesInput(ToolInput):
    category: MemoryCategory | None = None


class ForgetMemoryInput(ToolInput):
    memory_id: str = Field(pattern=r"^mem_[0-9a-f]{32}$")


def _precheck_remember(args: RememberInput, clock: Clock) -> None:
    sanitize_memory_text(args.content)  # recusa segredos antes de incomodar o humano


def _preview_remember(args: RememberInput) -> str:
    return f"Lembrar ({CATEGORY_LABELS[args.category]}): \"{args.content}\""


@define_tool(
    name="remember",
    description="Guarda um fato ou preferência do usuário para lembrar em conversas futuras. "
    "Use só quando o usuário pedir para lembrar algo ou declarar uma preferência duradoura.",
    input_model=RememberInput,
    effect_class="local_write",
    permissions={"memory:write"},
    data_access=("memory",),
    timeout_seconds=5,
    max_concurrency=2,
    preview=_preview_remember,
    precheck=_precheck_remember,
)
async def remember(args: RememberInput, ctx: ToolContext) -> ToolResult:
    repo = MemoryRepository(ctx.db, ctx.clock)
    await _require_enabled(repo, ctx.user_id)
    item = await repo.add(ctx.user_id, args.category, args.content, source="assistant",
                          actor=f"assistant:{ctx.session_id}")
    return ToolResult(data={"memory_id": item.id, "category": item.category.value},
                      summary="Memória guardada.", audit_details={"memory_id": item.id})


@define_tool(
    name="list_memories",
    description="Lista o que o Rafael lembra sobre o usuário.",
    input_model=ListMemoriesInput,
    effect_class="read_only",
    permissions={"memory:read"},
    data_access=("memory",),
    timeout_seconds=5,
    max_concurrency=4,
)
async def list_memories(args: ListMemoriesInput, ctx: ToolContext) -> ToolResult:
    repo = MemoryRepository(ctx.db, ctx.clock)
    await _require_enabled(repo, ctx.user_id)
    items = await repo.list_items(ctx.user_id, category=args.category, limit=50)
    return ToolResult(
        data={"memories": [{"id": i.id, "category": i.category.value, "content": i.content}
                           for i in items], "count": len(items)},
        summary=f"{len(items)} memória(s).",
        untrusted=True,
        audit_details={"count": len(items)},
    )


@define_tool(
    name="forget_memory",
    description="Apaga uma memória pelo id (obtido com list_memories).",
    input_model=ForgetMemoryInput,
    effect_class="local_write",
    requires_approval=True,
    permissions={"memory:write"},
    data_access=("memory",),
    timeout_seconds=5,
    max_concurrency=2,
    preview=lambda args: f"Apagar a memória {args.memory_id}.",
)
async def forget_memory(args: ForgetMemoryInput, ctx: ToolContext) -> ToolResult:
    repo = MemoryRepository(ctx.db, ctx.clock)
    await repo.delete(ctx.user_id, args.memory_id, actor=f"assistant:{ctx.session_id}")
    return ToolResult(data={"memory_id": args.memory_id}, summary="Memória apagada.",
                      audit_details={"memory_id": args.memory_id})
