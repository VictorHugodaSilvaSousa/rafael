"""Registro de ferramentas sem ``if/elif``.

Cada ferramenta é declarada uma vez, junto do handler::

    @define_tool(
        name="list_notes",
        description="Lista notas do usuário.",
        input_model=ListNotesInput,
        effect_class="read_only",
        permissions={"notes:read"},
        timeout_seconds=5,
        max_concurrency=4,
    )
    async def list_notes(args: ListNotesInput, ctx: ToolContext) -> ToolResult: ...

O decorador deriva o ``ToolSpec`` (o ``input_schema`` vem do modelo Pydantic, e
``handler_name`` vem do módulo e da função) e devolve um ``ToolDefinition``. O
``ToolRegistry`` guarda as definições num dicionário indexado pelo nome.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from rafael.core.clock import Clock
from rafael.core.errors import NotFoundError
from rafael.messaging.gateway import MessageGateway
from rafael.security.paths import PathGuard
from rafael.storage.database import DatabaseAccess
from rafael.system.actions import SystemActions
from rafael.tools.audit import Scalar
from rafael.tools.schemas import EffectClass, ToolSpec

InputT = TypeVar("InputT", bound=BaseModel)


class ToolInput(BaseModel):
    """Base de todo modelo de entrada: fechado, imutável e com espaços removidos."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


@dataclass(frozen=True, slots=True)
class RuntimeInfo:
    version: str
    started_at: datetime
    data_dir: Path


@dataclass(frozen=True, slots=True)
class ToolServices:
    """Serviços das ações sensíveis (ausentes = ação indisponível)."""

    system: SystemActions | None = None
    messaging: MessageGateway | None = None


@dataclass(frozen=True, slots=True)
class PrepareContext:
    """O que ``prepare`` pode consultar (sem banco: só valida e descreve)."""

    user_id: str
    clock: Clock
    paths: PathGuard | None
    services: ToolServices


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Capacidades entregues a um handler. Ferramentas ``read_only`` recebem ``db``
    somente leitura. Não há acesso a settings nem a segredos."""

    user_id: str
    session_id: str
    tool_call_id: str
    db: DatabaseAccess
    clock: Clock
    runtime: RuntimeInfo
    paths: PathGuard | None
    services: ToolServices = field(default_factory=ToolServices)


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Resultado de um handler.

    ``untrusted=True`` indica conteúdo recuperado (notas, nomes de arquivo), que deve
    entrar no prompt embrulhado por ``wrap_untrusted`` e contamina o turno.
    ``audit_details`` vai para a auditoria (escalares; nada de conteúdo do usuário).
    """

    data: dict[str, Any]
    summary: str
    untrusted: bool = False
    audit_details: dict[str, Scalar] = field(default_factory=dict)


Handler = Callable[[InputT, ToolContext], Awaitable[ToolResult]]
Precheck = Callable[[InputT, Clock], None]
Preview = Callable[[InputT], str]
# Valida contra o estado real (contato existe? arquivo existe?) e devolve a prévia que o
# humano verá na aprovação. Lança RafaelError se a ação não puder ser feita.
Prepare = Callable[[InputT, PrepareContext], Awaitable[str]]


@dataclass(frozen=True, slots=True)
class ToolDefinition(Generic[InputT]):
    spec: ToolSpec
    input_model: type[InputT]
    handler: Handler[InputT]
    preview: Preview[InputT] | None = None
    precheck: Precheck[InputT] | None = None
    prepare: Prepare[InputT] | None = None

    def describe(self, args: InputT) -> str:
        """Resumo legível mostrado ao humano na aprovação."""
        if self.preview is not None:
            return self.preview(args)
        return f"{self.spec.name}({args.model_dump_json()})"


def define_tool(
    *,
    name: str,
    description: str,
    input_model: type[InputT],
    effect_class: EffectClass,
    permissions: Iterable[str],
    timeout_seconds: float,
    max_concurrency: int,
    requires_approval: bool = False,
    data_access: Iterable[str] = (),
    version: int = 1,
    preview: Preview[InputT] | None = None,
    precheck: Precheck[InputT] | None = None,
    prepare: Prepare[InputT] | None = None,
) -> Callable[[Handler[InputT]], ToolDefinition[InputT]]:
    def decorator(handler: Handler[InputT]) -> ToolDefinition[InputT]:
        handler_name = f"{handler.__module__.rsplit('.', 1)[-1]}.{handler.__name__}"
        spec = ToolSpec(
            name=name,
            version=version,
            description=description,
            input_schema=input_model.model_json_schema(),
            effect_class=effect_class,
            requires_approval=requires_approval,
            permissions=frozenset(permissions),
            data_access=tuple(data_access),
            timeout_seconds=timeout_seconds,
            max_concurrency=max_concurrency,
            handler_name=handler_name,
        )
        return ToolDefinition(spec, input_model, handler, preview, precheck, prepare)

    return decorator


class UnknownToolError(NotFoundError):
    code = "unknown_tool"
    default_public_message = "Ferramenta desconhecida."


class ToolRegistry:
    def __init__(self, definitions: Iterable[ToolDefinition[Any]] = ()) -> None:
        self._tools: dict[str, ToolDefinition[Any]] = {}
        for definition in definitions:
            self.register(definition)

    def register(self, definition: ToolDefinition[Any]) -> None:
        name = definition.spec.name
        if name in self._tools:
            raise ValueError(f"ferramenta já registrada: {name}")
        if definition.input_model.model_config.get("extra") != "forbid":
            raise ValueError(f"{name}: input_model precisa ter extra='forbid'")
        self._tools[name] = definition

    def get(self, name: str) -> ToolDefinition[Any]:
        definition = self._tools.get(name)
        if definition is None:
            raise UnknownToolError(f"ferramenta não registrada: {name!r}")
        return definition

    def specs(self) -> list[ToolSpec]:
        return [d.spec for d in self._tools.values()]

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)
