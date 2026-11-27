"""Controle da memória pelo humano (painel). Toda escrita exige sessão + CSRF.

Adicionar pelo painel não passa por aprovação: quem adiciona já é o humano autenticado.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from rafael.api.auth import CsrfPrincipal, Ctx, Principal
from rafael.memory.models import MAX_MEMORY_CHARS, MemoryCategory, MemorySettings

router = APIRouter(prefix="/api/memory", tags=["memory"])

MemoryId = Annotated[str, Path(pattern=r"^mem_[0-9a-f]{32}$")]


class NewMemory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=MAX_MEMORY_CHARS)
    category: MemoryCategory = MemoryCategory.OTHER


class DeleteAll(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Proteção contra clique acidental / script: precisa digitar exatamente.
    confirm: str = Field(pattern=r"^APAGAR$")


@router.get("/settings")
async def get_settings(ctx: Ctx, principal: Principal) -> MemorySettings:
    return await ctx.memory.get_settings(principal.user_id)


@router.put("/settings")
async def put_settings(body: MemorySettings, ctx: Ctx, principal: CsrfPrincipal) -> MemorySettings:
    return await ctx.memory.update_settings(principal.user_id, body,
                                            actor=f"user:{principal.session_id}")


@router.get("")
async def list_memories(
    ctx: Ctx, principal: Principal, category: Annotated[MemoryCategory | None, Query()] = None
) -> list[dict[str, Any]]:
    items = await ctx.memory.list_items(principal.user_id, category=category)
    return [item.model_dump(mode="json") for item in items]


@router.post("")
async def add_memory(body: NewMemory, ctx: Ctx, principal: CsrfPrincipal) -> dict[str, Any]:
    item = await ctx.memory.add(principal.user_id, body.category, body.content, source="user",
                                actor=f"user:{principal.session_id}")
    return item.model_dump(mode="json")


@router.delete("/{memory_id}")
async def delete_memory(memory_id: MemoryId, ctx: Ctx,
                        principal: CsrfPrincipal) -> dict[str, str]:
    await ctx.memory.delete(principal.user_id, memory_id, actor=f"user:{principal.session_id}")
    return {"deleted": memory_id}


@router.post("/delete-all")
async def delete_all(body: DeleteAll, ctx: Ctx, principal: CsrfPrincipal) -> dict[str, int]:
    removed = await ctx.memory.delete_all(principal.user_id, actor=f"user:{principal.session_id}")
    return {"deleted": removed}


@router.get("/export")
async def export(ctx: Ctx, principal: Principal) -> JSONResponse:
    data = await ctx.memory.export(principal.user_id, actor=f"user:{principal.session_id}")
    return JSONResponse(data, headers={
        "Content-Disposition": 'attachment; filename="rafael-memoria.json"'})


@router.get("/history")
async def history(ctx: Ctx, principal: Principal) -> list[dict[str, Any]]:
    return [h.model_dump(mode="json") for h in await ctx.memory.history(principal.user_id)]
