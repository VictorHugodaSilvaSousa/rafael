"""Controles leves para latência, orçamento de CPU/RAM e degradação segura."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeBudget:
    max_workers: int
    allow_heavy: bool
    background_interval: float
    response_timeout: float


def adaptive_budget(cpu: float, memory: float, voice_active: bool = True) -> RuntimeBudget:
    """Calcula um orçamento simples sem criar threads nem fazer I/O."""
    load = max(0.0, min(100.0, max(float(cpu), float(memory))))
    if load >= 90:
        workers, heavy, interval, timeout = 1, False, 4.0, 12.0
    elif load >= 75:
        workers, heavy, interval, timeout = 2, False, 2.5, 15.0
    elif load >= 55:
        workers, heavy, interval, timeout = 3, not voice_active, 1.5, 20.0
    else:
        workers, heavy, interval, timeout = 4, True, 1.0, 30.0
    if voice_active:
        workers = min(workers, 2 if load >= 55 else 3)
    return RuntimeBudget(workers, heavy, interval, timeout)
