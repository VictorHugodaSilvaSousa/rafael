"""Cérebro com reserva: se o Gemini estourar a cota (erro 429) ou ficar fora do ar, o objetivo continua no Ollama local.

* só erros de cota, sobrecarga, rede ou tempo disparam a troca; erro de lógica (bug) continua aparecendo;
* depois de uma falha de cota o Gemini fica de molho por ``cool_seconds`` (padrão 5 min), sem martelar a API;
* a reserva é criada só na hora de usar (``make_secondary``) e pode ser ``None`` (Ollama desligado): aí o erro original segue;
* o texto do objetivo é o mesmo que iria ao Gemini, e o Ollama é local: nada novo sai do PC.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable

QUOTA = re.compile(r"(429|resource[_ ]?exhausted|quota|rate.?limit|too many requests|503|unavailable|overloaded|timed? ?out|"
                   r"timeout|connection|network|temporarily|deadline)", re.I)


def is_quota_error(exc: BaseException) -> bool:
    return bool(QUOTA.search(f"{type(exc).__name__} {exc}")) or isinstance(exc, (TimeoutError, ConnectionError))


class FallbackBrain:
    def __init__(self, primary: Any, make_secondary: Callable[[], Any | None], log: Callable[[str], None] = print,
                 cool_seconds: float = 300.0, clock: Callable[[], float] = time.monotonic):
        self._primary, self._make_secondary = primary, make_secondary
        self._log, self._cool, self._clock = log, float(cool_seconds), clock
        self._secondary: Any | None = None
        self._cool_until = 0.0
        self.switches = 0

    def _backup(self) -> Any | None:
        if self._secondary is None:
            try:
                self._secondary = self._make_secondary()
            except Exception:  # noqa: BLE001 - sem reserva configurada
                self._secondary = None
        return self._secondary

    @staticmethod
    def _runner(brain: Any):
        return brain.answer_with_tools if hasattr(brain, "answer_with_tools") else brain.answer

    async def answer_with_tools(self, text: str) -> dict:
        if self._clock() >= self._cool_until:
            try:
                return await self._runner(self._primary)(text)
            except Exception as exc:  # noqa: BLE001
                backup = self._backup() if is_quota_error(exc) else None
                if backup is None:
                    raise
                self._cool_until = self._clock() + self._cool
                self.switches += 1
                self._log(f"SYS: Gemini indisponível ({type(exc).__name__}); continuo no modelo local.")
                outcome = await self._runner(backup)(text)
                return {**outcome, "fallback": True}
        backup = self._backup()
        if backup is None:  # de molho, mas sem reserva: tenta o Gemini mesmo assim
            return await self._runner(self._primary)(text)
        outcome = await self._runner(backup)(text)
        return {**outcome, "fallback": True}

    async def answer(self, text: str) -> dict:  # compatível com quem chama .answer
        return await self.answer_with_tools(text)
