"""Ações sensíveis no PC: Lixeira, desligar/reiniciar e abrir programas.

Todas passam por aprovação humana. ``trash_item`` e ``shutdown_computer`` são ``destructive``
e exigem **aprovação reforçada** (digitar CONFIRMAR). O ``prepare`` de cada uma valida contra
o estado real e monta a prévia exata que o humano aprova.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from rafael.core.errors import InputValidationError, PathNotAllowedError
from rafael.security.paths import PathGuard, ResolvedPath
from rafael.system.actions import SystemActions
from rafael.tools.registry import (
    PrepareContext,
    ToolContext,
    ToolInput,
    ToolResult,
    ToolServices,
    define_tool,
)


def _system(services: ToolServices) -> SystemActions:
    if services.system is None:
        raise InputValidationError("ações do sistema desligadas",
                                   public_message="Ações do sistema estão desligadas "
                                   "(RAFAEL_SENSITIVE_ACTIONS_ENABLED).")
    return services.system


# ------------------------------------------------------------------ Lixeira
class TrashInput(ToolInput):
    root: str = Field(min_length=1, max_length=64,
                      description="Nome da pasta permitida (ver list_files)")
    path: str = Field(min_length=1, max_length=1024,
                      description="Caminho relativo do arquivo ou pasta a mover para a Lixeira")


async def _resolve_trash_target(args: TrashInput, paths: PathGuard | None,
                                system: SystemActions) -> tuple[ResolvedPath, str]:
    if paths is None:
        raise InputValidationError("sem raízes", public_message="Nenhuma pasta foi liberada "
                                   "para o Rafael (RAFAEL_FILE_ROOTS).")
    target = paths.resolve(args.root, args.path)
    if target.resolved == paths.resolve(args.root, "").resolved:
        raise PathNotAllowedError("tentou apagar a raiz",
                                  public_message="Não é permitido mover a pasta raiz inteira.")
    if not target.resolved.exists():
        raise InputValidationError("item inexistente",
                                   public_message="Arquivo ou pasta não encontrado.")
    kind = "pasta" if target.resolved.is_dir() else "arquivo"
    if not await system.can_recycle(target.resolved):
        raise InputValidationError(
            "unidade sem Lixeira",
            public_message="Essa unidade não tem Lixeira; o item seria apagado de vez, "
            "então a ação foi recusada.")
    return target, kind


async def _prepare_trash(args: TrashInput, ctx: PrepareContext) -> str:
    target, kind = await _resolve_trash_target(args, ctx.paths, _system(ctx.services))
    return f"Mover para a Lixeira ({kind}): {target.resolved}  [recuperável pela Lixeira]"


@define_tool(
    name="trash_item",
    description="Move um arquivo ou pasta (dentro de uma pasta permitida) para a Lixeira do "
    "Windows. Recuperável; nunca apaga permanentemente.",
    input_model=TrashInput,
    effect_class="destructive",
    requires_approval=True,
    permissions={"files:trash"},
    data_access=("filesystem:allowed_roots",),
    timeout_seconds=30,
    max_concurrency=1,
    prepare=_prepare_trash,
)
async def trash_item(args: TrashInput, ctx: ToolContext) -> ToolResult:
    system = _system(ctx.services)
    target, kind = await _resolve_trash_target(args, ctx.paths, system)
    await system.recycle(target.resolved)
    return ToolResult(data={"moved_to_recycle_bin": str(target.resolved), "kind": kind},
                      summary=f"{kind.capitalize()} movido(a) para a Lixeira.",
                      audit_details={**target.audit_details(), "kind": kind})


# ------------------------------------------------------------------ energia
class ShutdownInput(ToolInput):
    action: Literal["shutdown", "restart"] = Field(
        default="shutdown", description="shutdown (desligar) ou restart (reiniciar)")


async def _prepare_shutdown(args: ShutdownInput, ctx: PrepareContext) -> str:
    system = _system(ctx.services)
    if not system.supported:
        raise InputValidationError("sem suporte",
                                   public_message="Esta ação só está disponível no Windows.")
    verb = "Reiniciar" if args.action == "restart" else "Desligar"
    return (f"{verb} o computador em {system.shutdown_delay_seconds} segundos. Salve seus "
            "trabalhos; dá para cancelar no painel (Status > Cancelar desligamento).")


@define_tool(
    name="shutdown_computer",
    description="Desliga ou reinicia o computador após uma contagem regressiva cancelável.",
    input_model=ShutdownInput,
    effect_class="destructive",
    requires_approval=True,
    permissions={"system:power"},
    data_access=("system:power",),
    timeout_seconds=15,
    max_concurrency=1,
    prepare=_prepare_shutdown,
)
async def shutdown_computer(args: ShutdownInput, ctx: ToolContext) -> ToolResult:
    pending = await _system(ctx.services).shutdown(restart=args.action == "restart")
    return ToolResult(data={"action": args.action, "at": pending.at.isoformat()},
                      summary=f"Contagem iniciada: {args.action} às "
                      f"{pending.at.astimezone():%H:%M:%S}. Cancele no painel se mudar de ideia.",
                      audit_details={"action": args.action})


class CancelShutdownInput(ToolInput):
    pass


@define_tool(
    name="cancel_shutdown",
    description="Cancela um desligamento/reinício agendado.",
    input_model=CancelShutdownInput,
    effect_class="local_write",
    permissions={"system:power"},
    data_access=("system:power",),
    timeout_seconds=15,
    max_concurrency=1,
    preview=lambda args: "Cancelar o desligamento/reinício agendado.",
)
async def cancel_shutdown(args: CancelShutdownInput, ctx: ToolContext) -> ToolResult:
    cancelled = await _system(ctx.services).cancel_shutdown()
    return ToolResult(data={"cancelled": cancelled},
                      summary="Desligamento cancelado." if cancelled
                      else "Não havia desligamento agendado.")


# ------------------------------------------------------------------ programas
class ListProgramsInput(ToolInput):
    query: str | None = Field(default=None, max_length=100,
                              description="Parte do nome do programa")
    limit: int = Field(default=50, ge=1, le=200)


class OpenProgramInput(ToolInput):
    name: str = Field(min_length=1, max_length=200,
                      description="Nome exato do programa, como aparece em list_programs")


@define_tool(
    name="list_programs",
    description="Lista programas e aplicativos do Menu Iniciar que o Rafael pode abrir.",
    input_model=ListProgramsInput,
    effect_class="read_only",
    permissions={"apps:read"},
    data_access=("start_menu",),
    timeout_seconds=40,
    max_concurrency=2,
)
async def list_programs(args: ListProgramsInput, ctx: ToolContext) -> ToolResult:
    apps = await _system(ctx.services).search(args.query, limit=args.limit)
    return ToolResult(data={"programs": [a.name for a in apps], "count": len(apps)},
                      summary=f"{len(apps)} programa(s).", untrusted=True,
                      audit_details={"count": len(apps)})


async def _prepare_open(args: OpenProgramInput, ctx: PrepareContext) -> str:
    app = await _system(ctx.services).find(args.name)
    return f"Abrir o programa \"{app.name}\" ({app.app_id}), sem argumentos."


@define_tool(
    name="open_program",
    description="Abre um programa ou aplicativo do Menu Iniciar pelo nome exato (sem argumentos).",
    input_model=OpenProgramInput,
    effect_class="external_side_effect",
    requires_approval=True,
    permissions={"apps:launch"},
    data_access=("start_menu",),
    timeout_seconds=40,
    max_concurrency=2,
    prepare=_prepare_open,
)
async def open_program(args: OpenProgramInput, ctx: ToolContext) -> ToolResult:
    system = _system(ctx.services)
    app = await system.find(args.name)
    await system.launch(app)
    return ToolResult(data={"opened": app.name}, summary=f"\"{app.name}\" aberto.",
                      audit_details={"app": app.name})
