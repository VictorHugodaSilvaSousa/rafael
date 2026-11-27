"""Executor de ferramentas: o único caminho entre uma tool call e um handler.

Pipeline de ``execute`` (chamada vinda do LLM)::

    1. ferramenta existe no registry?
    2. remove campos de autoaprovação ("confirmed": true vira só pedido)
    3. valida o schema (Pydantic, extra=forbid)
    4. pré-checagem semântica (ex.: lembrete no passado), antes de pedir aprovação
    5. política → DENY | REQUIRE_APPROVAL (cria ApprovalRequest e PARA) | ALLOW
    6. semáforo por ferramenta + timeout cobrindo espera e execução
    7. auditoria do resultado (sempre, inclusive falhas e cancelamento)

``execute_approved`` é chamado apenas pelo fluxo do humano, depois do ``approve``. Ele
executa **os argumentos armazenados na ApprovalRequest**, ou seja, exatamente o que o
humano viu. Antes disso, consome a aprovação (uso único, hash do payload, expiração).

Falhas esperadas viram ``ExecutionOutcome``. Exceções só passam em cancelamento.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from rafael.core.clock import Clock
from rafael.core.errors import (
    ApprovalError,
    InputValidationError,
    NotFoundError,
    RafaelError,
    ToolTimeoutError,
)
from rafael.core.logging import bind_context, get_logger
from rafael.security.paths import PathGuard
from rafael.security.sessions import HumanPrincipal
from rafael.storage.database import Database, DatabaseAccess, ReadOnlyDatabase
from rafael.tools.approvals import (
    ApprovalGrant,
    ApprovalService,
    payload_hash,
    strip_model_approval_claims,
)
from rafael.tools.audit import AuditEvent, AuditLog, Scalar
from rafael.tools.permissions import CallContext, Decision, PermissionPolicy
from rafael.tools.registry import (
    PrepareContext,
    RuntimeInfo,
    ToolContext,
    ToolDefinition,
    ToolRegistry,
    ToolResult,
    ToolServices,
    UnknownToolError,
)
from rafael.tools.schemas import KNOWN_PERMISSIONS

log = get_logger(__name__)

MAX_RESULT_BYTES = 64 * 1024


class ExecutionStatus(StrEnum):
    SUCCESS = "success"
    PENDING_APPROVAL = "pending_approval"
    DENIED = "denied"
    INVALID = "invalid"
    ERROR = "error"
    TIMEOUT = "timeout"


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: Mapping[str, Any]
    id: str = ""


@dataclass(frozen=True, slots=True)
class Caller:
    """Quem está pedindo. Construído pela camada de API a partir da sessão autenticada."""

    session_id: str
    user_id: str
    authenticated: bool
    granted_permissions: frozenset[str] = KNOWN_PERMISSIONS
    tainted: bool = False

    @classmethod
    def from_principal(
        cls, principal: HumanPrincipal, *, session_id: str | None = None, tainted: bool = False
    ) -> Caller:
        return cls(
            session_id=session_id or principal.session_id,
            user_id=principal.user_id,
            authenticated=True,
            tainted=tainted,
        )


class ExecutionError(BaseModel):
    model_config = ConfigDict(frozen=True)
    code: str
    message: str


class ExecutionOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    tool_call_id: str
    tool_name: str
    status: ExecutionStatus
    summary: str
    data: dict[str, Any] | None = None
    untrusted: bool = False
    approval_id: str | None = None
    error: ExecutionError | None = None


class ToolExecutor:
    def __init__(
        self,
        *,
        registry: ToolRegistry,
        policy: PermissionPolicy,
        approvals: ApprovalService,
        audit: AuditLog,
        db: Database,
        clock: Clock,
        runtime: RuntimeInfo,
        paths: PathGuard | None = None,
        services: ToolServices | None = None,
    ) -> None:
        self._services = services or ToolServices()
        self._registry = registry
        self._policy = policy
        self._approvals = approvals
        self._audit = audit
        self._db = db
        self._read_only_db = ReadOnlyDatabase(db)
        self._clock = clock
        self._runtime = runtime
        self._paths = paths
        self._semaphores = {
            spec.name: asyncio.Semaphore(spec.max_concurrency) for spec in registry.specs()
        }

    # ------------------------------------------------------------------ entrada do LLM
    async def execute(self, call: ToolCall, caller: Caller) -> ExecutionOutcome:
        call_id = call.id or f"tc_{uuid.uuid4().hex}"
        with bind_context(session_id=caller.session_id, tool_call_id=call_id):
            return await self._execute(call, caller, call_id)

    async def _execute(self, call: ToolCall, caller: Caller, call_id: str) -> ExecutionOutcome:
        try:
            definition = self._registry.get(call.name)
        except UnknownToolError as exc:
            await self._audit_simple(caller, call.name, "tool.rejected", "invalid", exc.code)
            return self._failure(call_id, call.name, ExecutionStatus.INVALID, exc)

        if not isinstance(call.arguments, Mapping):
            exc = InputValidationError("argumentos não são um objeto")
            await self._audit_simple(caller, call.name, "tool.rejected", "invalid", exc.code)
            return self._failure(call_id, call.name, ExecutionStatus.INVALID, exc)

        clean, claimed = strip_model_approval_claims(call.arguments)
        if claimed:
            log.warning("model_claimed_approval", tool=call.name)

        try:
            args = self._validate(definition, clean)
        except InputValidationError as exc:
            await self._audit_simple(caller, call.name, "tool.rejected", "invalid", exc.code)
            return self._failure(call_id, call.name, ExecutionStatus.INVALID, exc)

        normalized = args.model_dump(mode="json")
        digest = payload_hash(definition.spec.name, definition.spec.version, normalized)
        decision = self._policy.decide(
            definition.spec,
            CallContext(caller.session_id, caller.authenticated, caller.granted_permissions,
                        caller.tainted),
        )

        if decision.decision is Decision.DENY:
            await self._audit.record(AuditEvent(
                event_type="tool.denied", status="denied", session_id=caller.session_id,
                user_id=caller.user_id, tool_name=definition.spec.name,
                effect_class=definition.spec.effect_class, payload_hash=digest,
                decision=decision.decision.value, details={"reason": decision.reason},
            ))
            return ExecutionOutcome(
                tool_call_id=call_id, tool_name=call.name, status=ExecutionStatus.DENIED,
                summary="Ação não permitida.",
                error=ExecutionError(code="permission_denied", message=decision.reason),
            )

        try:
            summary = await self._prepare(definition, args, caller)
        except RafaelError as exc:
            await self._audit_simple(caller, call.name, "tool.rejected", "invalid", exc.code)
            status = (ExecutionStatus.INVALID
                      if isinstance(exc, InputValidationError | NotFoundError)
                      else ExecutionStatus.DENIED)
            return self._failure(call_id, call.name, status, exc)

        if decision.decision is Decision.REQUIRE_APPROVAL:
            request = await self._approvals.create(
                session_id=caller.session_id, user_id=caller.user_id,
                tool_name=definition.spec.name, tool_version=definition.spec.version,
                arguments=normalized, summary=summary,
                effect_class=definition.spec.effect_class,
                model_claimed_approval=claimed, tainted=caller.tainted,
            )
            return ExecutionOutcome(
                tool_call_id=call_id, tool_name=call.name,
                status=ExecutionStatus.PENDING_APPROVAL,
                summary=request.summary,
                approval_id=request.id,
            )

        return await self._run(
            definition, args, caller, call_id, digest, decision.decision.value, None
        )

    # ------------------------------------------------------------------ fluxo do humano
    async def execute_approved(
        self, grant: ApprovalGrant, principal: HumanPrincipal
    ) -> ExecutionOutcome:
        """Executa uma ação aprovada, usando os argumentos armazenados (o que o humano viu)."""
        call_id = f"tc_{uuid.uuid4().hex}"
        try:
            request = await self._approvals.get(grant.approval_id, user_id=principal.user_id)
        except ApprovalError as exc:
            return self._failure(call_id, "unknown", ExecutionStatus.DENIED, exc)

        caller = Caller(session_id=request.session_id, user_id=principal.user_id,
                        authenticated=True)
        with bind_context(session_id=request.session_id, tool_call_id=call_id):
            try:
                definition = self._registry.get(request.tool_name)
                if definition.spec.version != request.tool_version:
                    raise ApprovalError("versão da ferramenta mudou desde a aprovação")
                args = self._validate(definition, request.arguments)
                # A política é reavaliada: uma ferramenta desabilitada depois da aprovação
                # não roda. A aprovação substitui apenas o REQUIRE_APPROVAL.
                decision = self._policy.decide(
                    definition.spec,
                    CallContext(caller.session_id, True, caller.granted_permissions),
                )
                if decision.decision is Decision.DENY:
                    raise ApprovalError(f"política nega a execução: {decision.reason}")
                # O mundo pode ter mudado desde a aprovação (arquivo sumiu, contato removido).
                await self._prepare(definition, args, caller)
                await self._approvals.consume(
                    approval_id=request.id, grant_token=grant.grant_token,
                    session_id=request.session_id, tool_name=request.tool_name,
                    tool_version=request.tool_version, arguments=request.arguments,
                )
            except RafaelError as exc:
                return self._failure(call_id, request.tool_name, ExecutionStatus.DENIED, exc)

            digest = payload_hash(definition.spec.name, definition.spec.version,
                                  request.arguments)
            outcome = await self._run(definition, args, caller, call_id, digest,
                                      "approved", request.id)
            await self._approvals.record_result(
                request.id, status=outcome.status.value, summary=outcome.summary
            )
            return outcome

    # ------------------------------------------------------------------ execução
    async def _prepare(self, definition: ToolDefinition[Any], args: Any, caller: Caller) -> str:
        if definition.prepare is None:
            return definition.describe(args)
        context = PrepareContext(user_id=caller.user_id, clock=self._clock, paths=self._paths,
                                 services=self._services)
        try:
            async with asyncio.timeout(definition.spec.timeout_seconds):
                return await definition.prepare(args, context)
        except TimeoutError:
            raise ToolTimeoutError(f"prepare de {definition.spec.name} excedeu o tempo") \
                from None

    def _validate(self, definition: ToolDefinition[Any], arguments: Mapping[str, Any]) -> Any:
        try:
            args = definition.input_model.model_validate(dict(arguments))
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'arguments'}: {err['msg']}"
                for err in exc.errors(include_input=False, include_url=False)
            )
            raise InputValidationError(problems, public_message=f"Parâmetros inválidos: "
                                                                f"{problems}") from None
        if definition.precheck is not None:
            definition.precheck(args, self._clock)
        return args

    async def _run(
        self,
        definition: ToolDefinition[Any],
        args: Any,
        caller: Caller,
        call_id: str,
        digest: str,
        decision: str,
        approval_id: str | None,
    ) -> ExecutionOutcome:
        spec = definition.spec
        db: DatabaseAccess = self._read_only_db if spec.effect_class == "read_only" else self._db
        ctx = ToolContext(
            user_id=caller.user_id, session_id=caller.session_id, tool_call_id=call_id,
            db=db, clock=self._clock, runtime=self._runtime, paths=self._paths,
            services=self._services,
        )
        semaphore = self._semaphores.setdefault(spec.name, asyncio.Semaphore(spec.max_concurrency))
        started = time.perf_counter()
        details: dict[str, Scalar] = {}
        status = ExecutionStatus.ERROR
        error_code: str | None = None
        try:
            try:
                async with asyncio.timeout(spec.timeout_seconds):
                    async with semaphore:
                        result = await definition.handler(args, ctx)
                self._check_size(result)
            except TimeoutError:
                status, error_code = ExecutionStatus.TIMEOUT, "timeout"
                return ExecutionOutcome(
                    tool_call_id=call_id, tool_name=spec.name, status=status,
                    summary="A ferramenta excedeu o tempo limite.",
                    error=ExecutionError(code="timeout",
                                         message=f"limite de {spec.timeout_seconds}s"),
                )
            except RafaelError as exc:
                error_code = exc.code
                return self._failure(call_id, spec.name, ExecutionStatus.ERROR, exc)
            except Exception as exc:
                # Fronteira: um bug no handler não pode derrubar o executor nem passar
                # sem registro. O detalhe vai para o log; o usuário recebe erro genérico.
                log.exception("tool_handler_crashed", tool=spec.name,
                              error_type=type(exc).__name__)
                error_code = "internal_error"
                return self._failure(call_id, spec.name, ExecutionStatus.ERROR, RafaelError())
            status = ExecutionStatus.SUCCESS
            details = dict(result.audit_details)
            return ExecutionOutcome(
                tool_call_id=call_id, tool_name=spec.name, status=status,
                summary=result.summary, data=result.data, untrusted=result.untrusted,
                approval_id=approval_id,
            )
        except asyncio.CancelledError:
            status, error_code = ExecutionStatus.ERROR, "cancelled"
            raise
        finally:
            await asyncio.shield(self._audit.record(AuditEvent(
                event_type="tool.executed", status=status.value, session_id=caller.session_id,
                user_id=caller.user_id, tool_call_id=call_id, tool_name=spec.name,
                effect_class=spec.effect_class, payload_hash=digest, decision=decision,
                error_code=error_code, approval_id=approval_id,
                duration_ms=round((time.perf_counter() - started) * 1000, 3), details=details,
            )))

    @staticmethod
    def _check_size(result: ToolResult) -> None:
        size = len(json.dumps(result.data, ensure_ascii=False, default=str).encode("utf-8"))
        if size > MAX_RESULT_BYTES:
            raise InputValidationError(
                f"resultado com {size} bytes excede {MAX_RESULT_BYTES}",
                public_message="O resultado da ferramenta é grande demais.",
            )

    async def _audit_simple(
        self, caller: Caller, tool: str, event: str, status: str, code: str
    ) -> None:
        await self._audit.record(AuditEvent(
            event_type=event, status=status, session_id=caller.session_id,
            user_id=caller.user_id, tool_name=tool[:64], error_code=code,
        ))

    @staticmethod
    def _failure(
        call_id: str, tool: str, status: ExecutionStatus, exc: RafaelError
    ) -> ExecutionOutcome:
        return ExecutionOutcome(
            tool_call_id=call_id, tool_name=tool, status=status, summary=exc.public_message,
            error=ExecutionError(code=exc.code, message=exc.public_message),
        )
