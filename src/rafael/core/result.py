"""Tipo ``Result`` mínimo para operações cujo erro é parte esperada do fluxo."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeAlias, TypeVar

from rafael.core.errors import RafaelError

T = TypeVar("T")
E = TypeVar("E", bound=RafaelError)


@dataclass(frozen=True, slots=True)
class Ok(Generic[T]):
    value: T

    @property
    def ok(self) -> bool:
        return True


@dataclass(frozen=True, slots=True)
class Err(Generic[E]):
    error: E

    @property
    def ok(self) -> bool:
        return False


Result: TypeAlias = Ok[T] | Err[E]


def unwrap(result: Ok[T] | Err[E]) -> T:
    """Devolve o valor ou relança o erro original (nunca um erro genérico)."""
    if isinstance(result, Ok):
        return result.value
    raise result.error
