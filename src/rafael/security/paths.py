"""Validação de caminhos para ferramentas de arquivo.

Modelo: o chamador (o LLM) nunca informa caminhos absolutos. Ele escolhe uma *raiz
permitida* pelo nome (ex.: ``"documents"``) e um caminho **relativo** dentro dela.

Rejeitamos, antes de tocar no disco:
- caminhos absolutos, drive letters, UNC (``\\\\server``), device paths (``\\\\?\\``), ``~``;
- qualquer componente ``..``;
- caracteres de controle, NUL e ``<>:"|?*`` (inclui alternate data streams ``a.txt:x``);
- nomes reservados do Windows (``CON``, ``NUL``, ``COM1``...) e componentes terminados em
  ponto/espaço (que o Windows trata como alias de outro nome).

Depois, no disco:
- qualquer componente que seja symlink ou junction é rejeitado;
- o caminho resolvido (``Path.resolve``) precisa continuar dentro da raiz;
- se o caminho resolvido difere do caminho literal (ex.: nome curto 8.3), é rejeitado.

Metacaracteres de shell (``;``, ``&&``, ``$()``, crases) que são válidos em nomes de
arquivo são tratados como texto literal: nada aqui é passado a um shell.

Limitação conhecida (TOCTOU): entre a validação e o uso, o arquivo pode ser trocado por
um link. Mitigação na Fase 2: abrir com ``O_NOFOLLOW`` onde existir e revalidar após abrir.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from rafael.core.errors import (
    FileTooLargeError,
    InputValidationError,
    NotFoundError,
    PathNotAllowedError,
)

MAX_PATH_CHARS = 1024
DEFAULT_MAX_FILE_BYTES = 1024 * 1024

_FORBIDDEN_CHARS = frozenset('<>:"|?*')
_WINDOWS_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


@dataclass(frozen=True, slots=True)
class ResolvedPath:
    root_name: str
    original: str
    resolved: Path

    def audit_details(self) -> dict[str, str]:
        """Caminho original e resolvido, como exigido para auditoria."""
        return {"root": self.root_name, "original_path": self.original,
                "resolved_path": str(self.resolved)}


def _norm(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)  # Python 3.12+
    if is_junction is not None and is_junction():
        return True
    try:
        st = path.lstat()
    except OSError:
        return False
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return bool(reparse and getattr(st, "st_file_attributes", 0) & reparse)


def _validate_text(user_path: str) -> list[str]:
    if len(user_path) > MAX_PATH_CHARS:
        raise InputValidationError("caminho longo demais")
    if (
        user_path.startswith(("/", "\\", "~"))
        or PureWindowsPath(user_path).drive
        or PureWindowsPath(user_path).is_absolute()
        or PurePosixPath(user_path).is_absolute()
    ):
        raise PathNotAllowedError("caminhos absolutos não são aceitos")
    if any(ord(ch) < 32 or ch in _FORBIDDEN_CHARS for ch in user_path):
        raise InputValidationError("caminho contém caracteres proibidos")

    parts: list[str] = []
    for part in user_path.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise PathNotAllowedError("travessia de diretório ('..') não é permitida")
        if part.endswith((".", " ")):
            raise InputValidationError("componente termina com ponto ou espaço")
        if part.split(".")[0].upper() in _WINDOWS_RESERVED:
            raise InputValidationError("nome reservado do sistema")
        parts.append(part)
    return parts


class PathGuard:
    def __init__(
        self, roots: Mapping[str, Path], *, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES
    ) -> None:
        if max_file_bytes <= 0:
            raise ValueError("max_file_bytes precisa ser positivo")
        self._roots: dict[str, Path] = {}
        for name, root in roots.items():
            resolved = root.resolve(strict=True)
            if not resolved.is_dir():
                raise ValueError(f"raiz permitida não é diretório: {name}")
            self._roots[name] = resolved
        self.max_file_bytes = max_file_bytes

    @property
    def root_names(self) -> tuple[str, ...]:
        return tuple(self._roots)

    def resolve(self, root_name: str, user_path: str) -> ResolvedPath:
        root = self._roots.get(root_name)
        if root is None:
            raise PathNotAllowedError(f"raiz desconhecida: {root_name!r}")
        parts = _validate_text(user_path)

        current = root
        for part in parts:
            current = current / part
            if _is_link(current):
                raise PathNotAllowedError("links simbólicos e junctions não são permitidos")

        literal = root.joinpath(*parts)
        resolved = literal.resolve(strict=False)
        root_norm = _norm(root)
        resolved_norm = _norm(resolved)
        if resolved_norm != root_norm and not resolved_norm.startswith(root_norm + os.sep):
            raise PathNotAllowedError("caminho resolvido fora da raiz permitida")
        if resolved_norm != _norm(literal):
            raise PathNotAllowedError("caminho resolve para um alias de outro arquivo")
        return ResolvedPath(root_name=root_name, original=user_path, resolved=resolved)

    def require_file(self, path: ResolvedPath) -> os.stat_result:
        """Garante que é um arquivo regular existente dentro do limite de tamanho."""
        try:
            st = path.resolved.stat()
        except FileNotFoundError:
            raise NotFoundError("arquivo inexistente") from None
        if not stat.S_ISREG(st.st_mode):
            raise InputValidationError("não é um arquivo regular")
        if st.st_size > self.max_file_bytes:
            raise FileTooLargeError(f"{st.st_size} bytes > limite {self.max_file_bytes}")
        return st

    def require_dir(self, path: ResolvedPath) -> None:
        if not path.resolved.exists():
            raise NotFoundError("diretório inexistente")
        if not path.resolved.is_dir():
            raise InputValidationError("não é um diretório")
