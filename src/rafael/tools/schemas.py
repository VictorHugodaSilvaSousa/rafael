"""Contrato declarativo de uma ferramenta (``ToolSpec``).

Toda ferramenta declara efeito, permissões, dados acessados, timeout e concorrência. As
invariantes abaixo são verificadas na construção, então uma spec inválida nem entra no
catálogo:

- ``external_side_effect`` e ``destructive`` exigem ``requires_approval=True``;
- só ferramentas ``read_only`` podem ser marcadas ``allow_unauthenticated``;
- o ``input_schema`` precisa ser um objeto fechado (``additionalProperties: false``);
- o schema não pode ter campos de "confirmação" (``confirmed``, ``approved``...): aprovação
  nunca é um parâmetro que o modelo preenche.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EffectClass = Literal["read_only", "local_write", "external_side_effect", "destructive"]
EFFECT_CLASSES: tuple[EffectClass, ...] = (
    "read_only",
    "local_write",
    "external_side_effect",
    "destructive",
)

KNOWN_PERMISSIONS = frozenset(
    {
        "system:read",
        "notes:read",
        "notes:write",
        "reminders:read",
        "reminders:write",
        "files:read",
        "memory:read",
        "memory:write",
        "files:trash",
        "system:power",
        "apps:read",
        "apps:launch",
        "messages:read",
        "messages:send",
    }
)

# Chaves que o modelo pode usar para "se autoaprovar". Nunca valem como aprovação.
MODEL_APPROVAL_CLAIM_KEYS = frozenset(
    {
        "confirmed",
        "confirm",
        "confirmation",
        "approved",
        "approval",
        "approval_id",
        "user_confirmed",
        "user_approved",
        "human_approved",
        "authorized",
        "force",
    }
)


class ToolSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    version: int = Field(default=1, ge=1)
    description: str = Field(min_length=1, max_length=500)
    input_schema: dict[str, Any]
    effect_class: EffectClass
    requires_approval: bool
    permissions: frozenset[str]
    data_access: tuple[str, ...] = ()
    allow_unauthenticated: bool = False
    timeout_seconds: float = Field(gt=0, le=60)
    max_concurrency: int = Field(ge=1, le=16)
    handler_name: str = Field(pattern=r"^[a-z][a-z0-9_.]{2,127}$")
    enabled: bool = True

    @model_validator(mode="after")
    def _invariants(self) -> ToolSpec:
        if self.effect_class in ("external_side_effect", "destructive") and not (
            self.requires_approval
        ):
            raise ValueError(f"{self.effect_class} exige requires_approval=True")
        if self.allow_unauthenticated and self.effect_class != "read_only":
            raise ValueError("apenas ferramentas read_only podem dispensar autenticação")
        unknown = self.permissions - KNOWN_PERMISSIONS
        if unknown:
            raise ValueError(f"permissões desconhecidas: {sorted(unknown)}")
        if not self.permissions:
            raise ValueError("toda ferramenta precisa declarar ao menos uma permissão")
        if self.input_schema.get("type") != "object":
            raise ValueError("input_schema precisa ter type=object")
        if self.input_schema.get("additionalProperties") is not False:
            raise ValueError("input_schema precisa ter additionalProperties=false")
        props = self.input_schema.get("properties", {})
        claims = {key for key in props if key.lower() in MODEL_APPROVAL_CLAIM_KEYS}
        if claims:
            raise ValueError(f"campos de aprovação não podem ser parâmetros: {sorted(claims)}")
        return self
