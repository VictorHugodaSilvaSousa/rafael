"""Catálogo de ferramentas embutidas: uma lista explícita, sem descoberta automática.

Para adicionar uma ferramenta: declare-a com ``define_tool`` num módulo de ``builtins/``,
inclua-a em ``BUILTIN_TOOLS`` e escreva os testes. Nada mais muda (sem if/elif).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from rafael.tools.builtins import (
    file_tools,
    memory_tools,
    message_tools,
    notes,
    reminders,
    system_info,
    system_tools,
)
from rafael.tools.registry import ToolDefinition, ToolRegistry

BUILTIN_TOOLS: tuple[ToolDefinition[Any], ...] = (
    system_info.get_system_status,
    notes.create_note,
    notes.list_notes,
    reminders.create_reminder,
    reminders.list_reminders,
    file_tools.list_files,
    memory_tools.remember,
    memory_tools.list_memories,
    memory_tools.forget_memory,
)

# Ações sensíveis: sempre exigem aprovação; podem ser desligadas por completo.
SENSITIVE_TOOLS: tuple[ToolDefinition[Any], ...] = (
    system_tools.trash_item,
    system_tools.shutdown_computer,
    system_tools.cancel_shutdown,
    system_tools.list_programs,
    system_tools.open_program,
    message_tools.list_contacts,
    message_tools.send_message,
)


def build_default_registry(*, sensitive_actions: bool = True) -> ToolRegistry:
    sensitive = SENSITIVE_TOOLS if sensitive_actions else tuple(
        replace(d, spec=d.spec.model_copy(update={"enabled": False})) for d in SENSITIVE_TOOLS)
    return ToolRegistry((*BUILTIN_TOOLS, *sensitive))
