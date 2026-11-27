"""Sanitização central de dados antes de qualquer log.

Três camadas, aplicadas recursivamente a dicts/listas/strings:

1. chaves sensíveis (``api_key``, ``authorization``, ``cookie``...) têm o valor mascarado;
2. segredos conhecidos (valores exatos registrados, como a chave do LLM) são removidos;
3. padrões de token (``sk-...``, ``Bearer ...``, JWT, ``?token=...``) e e-mails são mascarados.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import SecretBytes, SecretStr

REDACTED = "[REDACTED]"
MAX_STRING_LENGTH = 2000
_MAX_DEPTH = 8

# Chaves cujos valores nunca são registrados.
_SENSITIVE_KEY = re.compile(
    r"(passw|secret|token|api[-_]?key|apikey|authorization|cookie|credential|"
    r"private[-_]?key|csrf|bearer|grant)",
    re.IGNORECASE,
)
# Identificadores e hashes não são segredos e são necessários para correlação.
_SAFE_KEYS = frozenset(
    {"session_id", "tool_call_id", "correlation_id", "payload_hash", "approval_id", "token_count"}
)

_VALUE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), REDACTED),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"), REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), REDACTED),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), REDACTED),
    (
        re.compile(
            r"(?i)\b(api[-_]?key|apikey|access[-_]?token|token|secret|password|passwd|key)"
            r"(\s*[=:]\s*)([^\s&\"',;]+)"
        ),
        r"\1\2" + REDACTED,
    ),
    (re.compile(r"(?i)\b(cookie|set-cookie)(\s*:\s*)[^\r\n]+"), r"\1\2" + REDACTED),
)
_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")


def fingerprint(text: str) -> str:
    """Identificador estável de um texto sem revelar o conteúdo."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class Redactor:
    def __init__(self, known_secrets: Iterable[str] = ()) -> None:
        self._known: set[str] = set()
        for secret in known_secrets:
            self.register_secret(secret)

    def register_secret(self, value: str | SecretStr | None) -> None:
        if value is None:
            return
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        # Valores curtos demais gerariam falsos positivos em todo lugar.
        if len(raw) >= 8:
            self._known.add(raw)

    def redact_text(self, text: str) -> str:
        for secret in self._known:
            if secret in text:
                text = text.replace(secret, REDACTED)
        for pattern, replacement in _VALUE_PATTERNS:
            text = pattern.sub(replacement, text)
        text = _EMAIL.sub(r"\1***@\2", text)
        if len(text) > MAX_STRING_LENGTH:
            text = text[:MAX_STRING_LENGTH] + f"...[truncated {len(text) - MAX_STRING_LENGTH}]"
        return text

    def redact(self, value: Any, _depth: int = 0) -> Any:
        if _depth > _MAX_DEPTH:
            return "[max depth]"
        if isinstance(value, SecretStr | SecretBytes):
            return REDACTED
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, bytes | bytearray):
            return f"<bytes len={len(value)}>"
        if isinstance(value, Mapping):
            return {
                key: self._redact_item(str(key), item, _depth) for key, item in value.items()
            }
        if isinstance(value, list | tuple | set | frozenset):
            return [self.redact(item, _depth + 1) for item in value]
        if value is None or isinstance(value, bool | int | float):
            return value
        return self.redact_text(repr(value))

    def _redact_item(self, key: str, item: Any, depth: int) -> Any:
        if key not in _SAFE_KEYS and _SENSITIVE_KEY.search(key):
            return REDACTED
        return self.redact(item, depth + 1)
