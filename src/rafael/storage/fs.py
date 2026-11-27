"""Criação de diretórios e arquivos privados.

No POSIX aplicamos 0700/0600. No Windows o ``chmod`` só controla o atributo somente-leitura;
a proteção vem da ACL padrão do perfil do usuário (``%LOCALAPPDATA%``), que não é
acessível por outros usuários comuns. Ver docs/security.md.
"""

from __future__ import annotations

import os
from pathlib import Path


def ensure_private_dir(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        path.chmod(0o700)
    return path


def restrict_file(path: Path) -> None:
    if os.name == "posix" and path.exists():
        path.chmod(0o600)
