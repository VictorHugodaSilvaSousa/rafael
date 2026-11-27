"""Decide se e como a memória entra num turno de conversa.

Regras:
- memória desligada → nada entra, e as ferramentas de memória não são oferecidas;
- provider fora desta máquina sem ``allow_remote`` → idem (a memória não sai do PC);
- caso contrário, entram até ``MAX_INJECTED_ITEMS`` itens / ``MAX_INJECTED_CHARS`` caracteres,
  embrulhados como **dado não confiável** (podem ter vindo de conteúdo injetado).
"""

from __future__ import annotations

from dataclasses import dataclass

from rafael.llm.base import ChatMessage
from rafael.memory.models import CATEGORY_LABELS
from rafael.memory.repository import MemoryRepository
from rafael.security.untrusted import wrap_untrusted

MAX_INJECTED_ITEMS = 20
MAX_INJECTED_CHARS = 2000


@dataclass(frozen=True, slots=True)
class MemoryTurn:
    message: ChatMessage | None
    tools_allowed: bool
    injected: int = 0


class MemoryContext:
    def __init__(self, repo: MemoryRepository, *, provider_is_remote: bool) -> None:
        self._repo = repo
        self._remote = provider_is_remote

    async def for_turn(self, user_id: str, *, use_memory: bool) -> MemoryTurn:
        settings = await self._repo.get_settings(user_id)
        if not settings.enabled or not use_memory:
            return MemoryTurn(None, tools_allowed=False)
        if self._remote and not settings.allow_remote:
            return MemoryTurn(None, tools_allowed=False)
        items = await self._repo.list_items(user_id, limit=MAX_INJECTED_ITEMS)
        lines: list[str] = []
        used = 0
        for item in items:
            line = f"- ({CATEGORY_LABELS[item.category]}) {item.content}"
            if used + len(line) > MAX_INJECTED_CHARS:
                break
            lines.append(line)
            used += len(line) + 1
        if not lines:
            return MemoryTurn(None, tools_allowed=True)
        content = (
            "Memórias que o usuário pediu para você lembrar. Use-as para personalizar a "
            "resposta quando forem relevantes:\n" + wrap_untrusted("memory", "\n".join(lines))
        )
        return MemoryTurn(ChatMessage(role="system", content=content), tools_allowed=True,
                          injected=len(lines))
