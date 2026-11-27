"""Política de permissões: decide ``allow`` / ``require_approval`` / ``deny``.

A decisão depende só da spec registrada (código do Rafael), do contexto da chamada
(sessão autenticada, permissões concedidas, contaminação do turno) e do perfil. Nada do
que o modelo escreve nos argumentos entra aqui.

| Classe                 | strict            | balanced                                |
|------------------------|-------------------|-----------------------------------------|
| read_only              | permite*          | permite*                                |
| local_write            | aprovação         | permite*, ou aprovação se contaminado   |
| external_side_effect   | aprovação         | aprovação                               |
| destructive            | negado no MVP     | negado no MVP                           |

\\* a menos que a própria spec exija aprovação (nunca é rebaixada).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from rafael.config.profiles import PermissionProfile
from rafael.tools.schemas import ToolSpec


class Decision(StrEnum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    decision: Decision
    reason: str


@dataclass(frozen=True, slots=True)
class CallContext:
    session_id: str
    authenticated: bool
    granted_permissions: frozenset[str]
    tainted: bool = False


class PermissionPolicy:
    def __init__(
        self, profile: PermissionProfile = PermissionProfile.STRICT, *,
        allow_destructive: bool = False,
    ) -> None:
        self._profile = profile
        self._allow_destructive = allow_destructive

    def decide(self, spec: ToolSpec, ctx: CallContext) -> PolicyDecision:
        if not spec.enabled:
            return PolicyDecision(Decision.DENY, "ferramenta desabilitada")
        if not ctx.authenticated and not spec.allow_unauthenticated:
            return PolicyDecision(Decision.DENY, "sessão não autenticada")
        missing = spec.permissions - ctx.granted_permissions
        if missing:
            return PolicyDecision(Decision.DENY, f"permissões ausentes: {sorted(missing)}")

        if spec.effect_class == "destructive":
            if not self._allow_destructive:
                return PolicyDecision(Decision.DENY, "ações destrutivas desabilitadas")
            return PolicyDecision(Decision.REQUIRE_APPROVAL, "ação destrutiva")
        if spec.effect_class == "external_side_effect":
            return PolicyDecision(Decision.REQUIRE_APPROVAL, "efeito externo")
        if spec.requires_approval:
            return PolicyDecision(Decision.REQUIRE_APPROVAL, "exigido pela ferramenta")
        if spec.effect_class == "local_write":
            if self._profile is PermissionProfile.STRICT:
                return PolicyDecision(Decision.REQUIRE_APPROVAL, "perfil strict: escrita local")
            if ctx.tainted:
                return PolicyDecision(
                    Decision.REQUIRE_APPROVAL, "turno contém conteúdo não confiável"
                )
        return PolicyDecision(Decision.ALLOW, "permitido pela política")
