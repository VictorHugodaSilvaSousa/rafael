"""Hierarquia de erros do Rafael.

Cada erro carrega duas mensagens:

- ``public_message``: segura para mostrar ao usuário ou devolver pela API;
- ``detail``: contexto interno, que vai apenas para o log (já sanitizado pelo redator).

Stack traces nunca são devolvidos ao usuário.
"""

from __future__ import annotations

from typing import ClassVar


class RafaelError(Exception):
    code: ClassVar[str] = "internal_error"
    default_public_message: ClassVar[str] = "Ocorreu um erro interno."

    def __init__(self, detail: str = "", *, public_message: str | None = None) -> None:
        super().__init__(detail or self.default_public_message)
        self.detail = detail
        self.public_message = public_message or self.default_public_message

    def to_public(self) -> dict[str, str]:
        return {"code": self.code, "message": self.public_message}


class ConfigError(RafaelError):
    code = "config_error"
    default_public_message = "Configuração inválida."


class InputValidationError(RafaelError):
    code = "validation_error"
    default_public_message = "Parâmetros inválidos."


class AuthenticationError(RafaelError):
    code = "unauthenticated"
    default_public_message = "Autenticação necessária."


class PermissionDeniedError(RafaelError):
    code = "permission_denied"
    default_public_message = "Ação não permitida."


class RateLimitedError(RafaelError):
    code = "rate_limited"
    default_public_message = "Muitas requisições. Tente novamente em instantes."


class NotFoundError(RafaelError):
    code = "not_found"
    default_public_message = "Recurso não encontrado."


class PathNotAllowedError(PermissionDeniedError):
    code = "path_not_allowed"
    default_public_message = "Caminho fora dos diretórios permitidos."


class FileTooLargeError(InputValidationError):
    code = "file_too_large"
    default_public_message = "Arquivo excede o tamanho máximo permitido."


class ToolTimeoutError(RafaelError):
    code = "timeout"
    default_public_message = "A operação excedeu o tempo limite."


class ExternalServiceError(RafaelError):
    code = "external_service_error"
    default_public_message = "Um serviço externo falhou."


class StorageError(RafaelError):
    code = "storage_error"
    default_public_message = "Falha ao acessar o armazenamento local."


class ApprovalError(PermissionDeniedError):
    code = "approval_invalid"
    default_public_message = "Aprovação inválida."


class ApprovalNotFoundError(ApprovalError):
    code = "approval_not_found"
    default_public_message = "Aprovação não encontrada."


class ApprovalExpiredError(ApprovalError):
    code = "approval_expired"
    default_public_message = "A aprovação expirou."


class ApprovalAlreadyUsedError(ApprovalError):
    code = "approval_already_used"
    default_public_message = "A aprovação já foi utilizada ou decidida."


class ApprovalPayloadMismatchError(ApprovalError):
    code = "approval_payload_mismatch"
    default_public_message = "Os parâmetros não correspondem aos que foram aprovados."
