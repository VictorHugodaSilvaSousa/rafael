from __future__ import annotations

import pytest

from rafael.core.errors import InputValidationError
from rafael.memory.privacy import sanitize_memory_text


def test_normalizes_whitespace_and_control_chars() -> None:
    assert sanitize_memory_text("  gosto\x00 de\n\n café  ") == "gosto de café"


@pytest.mark.parametrize("text", ["", "   ", "\x00\x01"])
def test_empty_is_rejected(text: str) -> None:
    with pytest.raises(InputValidationError):
        sanitize_memory_text(text)


def test_length_limit() -> None:
    assert sanitize_memory_text("a" * 500)
    with pytest.raises(InputValidationError, match="longa"):
        sanitize_memory_text("a" * 501)


@pytest.mark.parametrize("text", [
    "minha senha: hunter22",
    "password=abc12345",
    "o token: xyz",
    "chave " + "sk-" + "A" * 30,
    "cartão 4111 1111 1111 1111",
    "PIN: 4321",
])
def test_secrets_are_refused(text: str) -> None:
    with pytest.raises(InputValidationError) as info:
        sanitize_memory_text(text)
    assert "não guarda segredos" in info.value.public_message


@pytest.mark.parametrize("text", [
    "Prefiro respostas curtas",
    "Minha irmã se chama Ana e faz aniversário em 12/05",
    "Treino às terças e quintas às 7h",
])
def test_normal_memories_are_accepted(text: str) -> None:
    assert sanitize_memory_text(text) == text
