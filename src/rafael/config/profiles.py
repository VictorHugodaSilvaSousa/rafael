"""Perfis de permissão.

- ``strict`` (padrão): toda escrita local exige aprovação humana.
- ``balanced``: escritas locais de baixo risco podem rodar sem aprovação, a menos que a
  ferramenta exija ou o turno esteja contaminado por conteúdo não confiável.

Em nenhum perfil ``external_side_effect`` ou ``destructive`` dispensam aprovação.
"""

from __future__ import annotations

from enum import StrEnum


class PermissionProfile(StrEnum):
    STRICT = "strict"
    BALANCED = "balanced"
