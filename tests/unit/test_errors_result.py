from __future__ import annotations

import pytest

from rafael.core.errors import (
    ApprovalError,
    ApprovalExpiredError,
    NotFoundError,
    PermissionDeniedError,
    RafaelError,
)
from rafael.core.result import Err, Ok, unwrap


def test_public_message_is_separate_from_internal_detail() -> None:
    err = NotFoundError("nota 42 não existe na tabela notes")
    public = err.to_public()
    assert public == {"code": "not_found", "message": "Recurso não encontrado."}
    assert "tabela" not in public["message"]
    assert err.detail.startswith("nota 42")


def test_custom_public_message() -> None:
    err = RafaelError("interno", public_message="Algo deu errado.")
    assert err.public_message == "Algo deu errado."


def test_approval_errors_are_permission_errors() -> None:
    # Quem trata "permissão negada" de forma genérica também barra aprovações inválidas.
    assert issubclass(ApprovalExpiredError, ApprovalError)
    assert issubclass(ApprovalError, PermissionDeniedError)


def test_result_ok_and_err() -> None:
    assert unwrap(Ok(3)) == 3
    assert Ok(3).ok and not Err(NotFoundError()).ok
    original = NotFoundError("x")
    with pytest.raises(NotFoundError) as info:
        unwrap(Err(original))
    assert info.value is original
