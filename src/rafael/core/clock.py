"""Relógio injetável. Todo código com expiração recebe um ``Clock``."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol

_DB_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FrozenClock:
    """Relógio controlável para testes."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, tzinfo=UTC)
        if self._now.tzinfo is None:
            raise ValueError("FrozenClock exige datetime com timezone")

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


def to_db(value: datetime) -> str:
    """Formato fixo em UTC: comparável lexicograficamente no SQLite."""
    if value.tzinfo is None:
        raise ValueError("datetime sem timezone não é aceito")
    return value.astimezone(UTC).strftime(_DB_FORMAT)


def from_db(value: str) -> datetime:
    return datetime.strptime(value, _DB_FORMAT).replace(tzinfo=UTC)
