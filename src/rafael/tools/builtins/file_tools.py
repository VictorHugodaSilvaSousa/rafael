"""``list_files``: lista o conteúdo de uma pasta dentro de uma raiz permitida.

Só lista e nunca lê conteúdo. Links simbólicos e junctions aparecem como ``link`` e
não são seguidos. O caminho passa pelo ``PathGuard`` (raiz nomeada + caminho relativo) e
é revalidado na thread de trabalho imediatamente antes do ``scandir``, o que reduz a
janela de TOCTOU.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from pydantic import Field

from rafael.core.errors import InputValidationError
from rafael.security.paths import PathGuard, ResolvedPath
from rafael.tools.registry import ToolContext, ToolInput, ToolResult, define_tool

MAX_ENTRIES = 200


class ListFilesInput(ToolInput):
    root: str = Field(min_length=1, max_length=64,
                      description="Nome de uma pasta permitida (ver configuração)")
    path: str = Field(default="", max_length=1024,
                      description="Caminho relativo dentro da pasta permitida")
    limit: int = Field(default=100, ge=1, le=MAX_ENTRIES)


def _entry_type(entry: os.DirEntry[str]) -> str:
    is_junction = getattr(entry, "is_junction", None)  # Python 3.12+
    if entry.is_symlink() or (is_junction is not None and is_junction()):
        return "link"
    if entry.is_dir(follow_symlinks=False):
        return "dir"
    if entry.is_file(follow_symlinks=False):
        return "file"
    return "other"


def _scan(guard: PathGuard, target: ResolvedPath, limit: int) -> tuple[list[dict[str, Any]], bool]:
    # Revalida imediatamente antes de abrir o diretório.
    again = guard.resolve(target.root_name, target.original)
    if again.resolved != target.resolved:
        raise InputValidationError("caminho mudou durante a operação")
    guard.require_dir(again)

    entries: list[dict[str, Any]] = []
    truncated = False
    with os.scandir(again.resolved) as it:
        for entry in it:
            if len(entries) >= limit:
                truncated = True
                break
            kind = _entry_type(entry)
            item: dict[str, Any] = {"name": entry.name, "type": kind}
            if kind == "file":
                item["size_bytes"] = entry.stat(follow_symlinks=False).st_size
            entries.append(item)
    entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
    return entries, truncated


@define_tool(
    name="list_files",
    description="Lista arquivos e subpastas dentro de uma pasta permitida. Não lê conteúdo.",
    input_model=ListFilesInput,
    effect_class="read_only",
    permissions={"files:read"},
    data_access=("filesystem:allowed_roots",),
    timeout_seconds=10,
    max_concurrency=2,
)
async def list_files(args: ListFilesInput, ctx: ToolContext) -> ToolResult:
    if ctx.paths is None or not ctx.paths.root_names:
        raise InputValidationError(
            "nenhuma raiz configurada",
            public_message="Nenhuma pasta foi liberada para o Rafael (RAFAEL_FILE_ROOTS).",
        )
    target = ctx.paths.resolve(args.root, args.path)
    entries, truncated = await asyncio.to_thread(_scan, ctx.paths, target, args.limit)
    return ToolResult(
        data={"root": args.root, "path": args.path, "entries": entries,
              "truncated": truncated, "available_roots": list(ctx.paths.root_names)},
        summary=f"{len(entries)} item(ns) em {args.root}/{args.path}".rstrip("/"),
        untrusted=True,
        audit_details={**target.audit_details(), "count": len(entries), "truncated": truncated},
    )
