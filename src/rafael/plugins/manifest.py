"""Manifesto de plugin, por enquanto apenas o modelo e a validação.

O Rafael **não carrega nem executa plugins** nesta fase. Não existe loader, e a importação
dinâmica (``importlib.import_module``) é banida pelo lint em ``src/``. Quando a execução
existir, será em subprocesso isolado, e só depois de revisão humana e conferência de hash.

Exigências do manifesto:
- origem somente ``local`` (instalado manualmente; nada é baixado);
- hash SHA-256 do conteúdo do plugin;
- permissões do vocabulário conhecido; ferramentas declaradas explicitamente;
- dependências com versão fixada (``nome==x.y.z``);
- faixa de compatibilidade com o Rafael.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from rafael.tools.schemas import KNOWN_PERMISSIONS

_SEMVER = r"^\d+\.\d+\.\d+$"


class PluginManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    version: str = Field(pattern=_SEMVER)
    origin: Literal["local"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    permissions: tuple[str, ...]
    tools: tuple[str, ...] = Field(min_length=1)
    dependencies: tuple[str, ...] = ()
    rafael_min_version: str = Field(pattern=_SEMVER)
    rafael_max_version: str = Field(pattern=_SEMVER)

    @field_validator("permissions")
    @classmethod
    def _known_permissions(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        unknown = set(value) - KNOWN_PERMISSIONS
        if unknown:
            raise ValueError(f"permissões desconhecidas: {sorted(unknown)}")
        return value

    @field_validator("tools")
    @classmethod
    def _tool_names(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for tool in value:
            if not tool.replace("_", "").isalnum() or not tool[:1].isalpha() or not tool.islower():
                raise ValueError(f"nome de ferramenta inválido: {tool!r}")
        return value

    @field_validator("dependencies")
    @classmethod
    def _pinned(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for dep in value:
            name, sep, version = dep.partition("==")
            if not sep or not name or not version or any(ch in dep for ch in "<>~!*; @"):
                raise ValueError(f"dependência precisa ser fixada como nome==versão: {dep!r}")
        return value

    def is_compatible_with(self, rafael_version: str) -> bool:
        def key(v: str) -> tuple[int, ...]:
            return tuple(int(part) for part in v.split("."))

        current = key(rafael_version)
        return key(self.rafael_min_version) <= current <= key(self.rafael_max_version)
