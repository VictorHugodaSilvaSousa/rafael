from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from rafael.tools.catalog import BUILTIN_TOOLS, build_default_registry
from rafael.tools.registry import (
    ToolContext,
    ToolInput,
    ToolRegistry,
    ToolResult,
    UnknownToolError,
    define_tool,
)


class EchoInput(ToolInput):
    text: str = Field(max_length=10)


@define_tool(
    name="echo_tool", description="Eco.", input_model=EchoInput, effect_class="read_only",
    permissions={"system:read"}, timeout_seconds=1, max_concurrency=1,
)
async def echo_tool(args: EchoInput, ctx: ToolContext) -> ToolResult:
    return ToolResult(data={"text": args.text}, summary=args.text)


def test_define_tool_derives_closed_schema_and_handler_name() -> None:
    spec = echo_tool.spec
    assert spec.input_schema["additionalProperties"] is False
    assert spec.input_schema["properties"]["text"]["maxLength"] == 10
    assert spec.handler_name == "test_registry.echo_tool"


def test_registry_lookup_and_duplicates() -> None:
    registry = ToolRegistry([echo_tool])
    assert registry.get("echo_tool") is echo_tool
    assert "echo_tool" in registry and len(registry) == 1
    with pytest.raises(UnknownToolError):
        registry.get("run_command")
    with pytest.raises(ValueError, match="já registrada"):
        registry.register(echo_tool)


def test_open_input_model_is_refused() -> None:
    class OpenInput(BaseModel):
        model_config = ConfigDict(extra="allow")

    # ToolSpec já recusa um schema aberto; o registry recusa mesmo se o schema enganar.
    with pytest.raises(ValidationError, match="additionalProperties"):
        define_tool(
            name="open_tool", description="x", input_model=OpenInput, effect_class="read_only",
            permissions={"system:read"}, timeout_seconds=1, max_concurrency=1,
        )(echo_tool.handler)


def test_invalid_declaration_fails_at_import_time() -> None:
    with pytest.raises(ValidationError, match="requires_approval"):
        define_tool(
            name="wipe_disk", description="x", input_model=EchoInput, effect_class="destructive",
            permissions={"system:read"}, timeout_seconds=1, max_concurrency=1,
        )(echo_tool.handler)


EXPECTED_EFFECTS = {
    "get_system_status": "read_only", "list_notes": "read_only", "list_reminders": "read_only",
    "list_files": "read_only", "list_memories": "read_only", "list_programs": "read_only",
    "list_contacts": "read_only",
    "create_note": "local_write", "create_reminder": "local_write", "remember": "local_write",
    "forget_memory": "local_write", "cancel_shutdown": "local_write",
    "open_program": "external_side_effect", "send_message": "external_side_effect",
    "trash_item": "destructive", "shutdown_computer": "destructive",
}


def test_default_catalog_is_exactly_the_expected_set() -> None:
    registry = build_default_registry()
    effects = {spec.name: spec.effect_class for spec in registry.specs()}
    assert effects == EXPECTED_EFFECTS
    # Nenhuma ferramenta genérica de shell/comando, nunca.
    assert not {n for n in effects if "command" in n or "shell" in n or "exec" in n}
    for spec in registry.specs():
        if spec.effect_class in ("external_side_effect", "destructive"):
            assert spec.requires_approval


def test_sensitive_tools_can_be_disabled() -> None:
    registry = build_default_registry(sensitive_actions=False)
    disabled = {s.name for s in registry.specs() if not s.enabled}
    assert disabled == {"trash_item", "shutdown_computer", "cancel_shutdown", "list_programs",
                        "open_program", "list_contacts", "send_message"}
    for definition in BUILTIN_TOOLS:
        spec = definition.spec
        assert spec.permissions and spec.data_access
        assert spec.timeout_seconds <= 10
        assert not spec.allow_unauthenticated
