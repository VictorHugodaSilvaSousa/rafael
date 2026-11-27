from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from rafael.tools.schemas import ToolSpec


def spec(**overrides: Any) -> ToolSpec:
    base: dict[str, Any] = {
        "name": "list_notes",
        "description": "Lista notas.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "effect_class": "read_only",
        "requires_approval": False,
        "permissions": frozenset({"notes:read"}),
        "timeout_seconds": 5,
        "max_concurrency": 2,
        "handler_name": "notes.list_notes",
    }
    base.update(overrides)
    return ToolSpec(**base)


def test_valid_spec() -> None:
    s = spec()
    assert s.enabled and s.version == 1 and not s.allow_unauthenticated


@pytest.mark.parametrize("effect", ["external_side_effect", "destructive"])
def test_dangerous_effects_must_require_approval(effect: str) -> None:
    with pytest.raises(ValidationError, match="requires_approval"):
        spec(effect_class=effect, requires_approval=False, permissions=frozenset({"notes:write"}))
    assert spec(effect_class=effect, requires_approval=True).requires_approval


def test_only_read_only_may_skip_authentication() -> None:
    assert spec(allow_unauthenticated=True).allow_unauthenticated
    with pytest.raises(ValidationError, match="read_only"):
        spec(effect_class="local_write", allow_unauthenticated=True)


def test_unknown_or_missing_permissions_rejected() -> None:
    with pytest.raises(ValidationError, match="desconhecidas"):
        spec(permissions=frozenset({"shell:exec"}))
    with pytest.raises(ValidationError, match="ao menos uma"):
        spec(permissions=frozenset())


def test_input_schema_must_be_closed_object() -> None:
    with pytest.raises(ValidationError, match="type=object"):
        spec(input_schema={"type": "string"})
    with pytest.raises(ValidationError, match="additionalProperties"):
        spec(input_schema={"type": "object", "properties": {}})


@pytest.mark.parametrize("field", ["confirmed", "Approved", "approval_id", "force"])
def test_schema_cannot_expose_approval_fields(field: str) -> None:
    schema = {"type": "object", "properties": {field: {"type": "boolean"}},
              "additionalProperties": False}
    with pytest.raises(ValidationError, match="aprovação"):
        spec(input_schema=schema)


@pytest.mark.parametrize("name", ["RunCommand", "a", "x y", "1tool", "a" * 70])
def test_invalid_names(name: str) -> None:
    with pytest.raises(ValidationError):
        spec(name=name)


def test_limits_are_bounded() -> None:
    with pytest.raises(ValidationError):
        spec(timeout_seconds=0)
    with pytest.raises(ValidationError):
        spec(timeout_seconds=600)
    with pytest.raises(ValidationError):
        spec(max_concurrency=0)


def test_spec_is_immutable() -> None:
    s = spec()
    with pytest.raises(ValidationError):
        s.requires_approval = True  # type: ignore[misc]
