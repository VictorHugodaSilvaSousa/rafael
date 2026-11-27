"""Métricas básicas em memória: contagem e latência por rota/status e por ferramenta."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class _Series:
    count: int = 0
    total_ms: float = 0.0
    max_ms: float = 0.0

    def observe(self, ms: float) -> None:
        self.count += 1
        self.total_ms += ms
        self.max_ms = max(self.max_ms, ms)

    def snapshot(self) -> dict[str, float]:
        avg = self.total_ms / self.count if self.count else 0.0
        return {"count": self.count, "avg_ms": round(avg, 2), "max_ms": round(self.max_ms, 2)}


class Metrics:
    def __init__(self) -> None:
        self._series: dict[str, _Series] = defaultdict(_Series)

    def observe(self, key: str, duration_ms: float) -> None:
        self._series[key].observe(duration_ms)

    def snapshot(self) -> dict[str, Any]:
        return {key: series.snapshot() for key, series in sorted(self._series.items())}
