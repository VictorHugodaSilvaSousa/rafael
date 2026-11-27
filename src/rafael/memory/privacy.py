"""Sanitização do que entra na memória.

- remove caracteres de controle e normaliza espaços;
- limita o tamanho por item;
- **recusa** guardar segredos (senhas, tokens, chaves, números de cartão): a memória não é
  um cofre, e esse conteúdo acabaria indo para o modelo de linguagem.
"""

from __future__ import annotations

import re
import unicodedata

from rafael.core.errors import InputValidationError
from rafael.memory.models import MAX_MEMORY_CHARS
from rafael.security.redaction import REDACTED, Redactor

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_SPACES = re.compile(r"\s+")
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_SECRET_WORDS = re.compile(r"(?i)\b(senha|password|passwd|pin|cvv|token|api[-_ ]?key)\b\s*[:=]")


def sanitize_memory_text(text: str) -> str:
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = _CONTROL.sub(" ", cleaned)
    cleaned = _SPACES.sub(" ", cleaned).strip()
    if not cleaned:
        raise InputValidationError("memória vazia", public_message="A memória está vazia.")
    if len(cleaned) > MAX_MEMORY_CHARS:
        raise InputValidationError(
            "memória longa demais",
            public_message=f"Cada memória pode ter no máximo {MAX_MEMORY_CHARS} caracteres.",
        )
    looks_secret = (
        REDACTED in Redactor().redact_text(cleaned)
        or _CARD.search(cleaned) is not None
        or _SECRET_WORDS.search(cleaned) is not None
    )
    if looks_secret:
        raise InputValidationError(
            "memória parece conter segredo",
            public_message="Isso parece uma senha, token ou número de cartão; "
            "o Rafael não guarda segredos na memória.",
        )
    return cleaned
