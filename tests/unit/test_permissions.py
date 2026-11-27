from __future__ import annotations

from typing import Any

import pytest

from rafael.config.profiles import PermissionProfile
from rafael.tools.permissions import CallContext, Decision, PermissionPolicy
from rafael.tools.schemas import KNOWN_PERMISSIONS, ToolSpec


def spec(effect: str, *, requires_approval: bool = False, **extra: Any) -> ToolSpec:
    return ToolSpec(
        name="tool_x",
        description="x",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        effect_class=effect,  # type: ignore[arg-type]
        requires_approval=requires_approval,
        permissions=frozenset({"notes:write"}),
        timeout_seconds=1,
        max_concurrency=1,
        handler_name="x.tool_x",
        **extra,
    )


def ctx(*, authenticated: bool = True, tainted: bool = False,
        granted: frozenset[str] = KNOWN_PERMISSIONS) -> CallContext:
    return CallContext(session_id="sess_1", authenticated=authenticated,
                       granted_permissions=granted, tainted=tainted)


STRICT = PermissionPolicy(PermissionProfile.STRICT)
BALANCED = PermissionPolicy(PermissionProfile.BALANCED)


@pytest.mark.parametrize(
    ("policy", "effect", "tainted", "expected"),
    [
        (STRICT, "read_only", False, Decision.ALLOW),
        (STRICT, "local_write", False, Decision.REQUIRE_APPROVAL),
        (STRICT, "external_side_effect", False, Decision.REQUIRE_APPROVAL),
        (STRICT, "destructive", False, Decision.DENY),
        (BALANCED, "read_only", True, Decision.ALLOW),
        (BALANCED, "local_write", False, Decision.ALLOW),
        (BALANCED, "local_write", True, Decision.REQUIRE_APPROVAL),
        (BALANCED, "external_side_effect", False, Decision.REQUIRE_APPROVAL),
        (BALANCED, "destructive", False, Decision.DENY),
    ],
)
def test_policy_matrix(policy: PermissionPolicy, effect: str, tainted: bool,
                       expected: Decision) -> None:
    needs = effect in ("external_side_effect", "destructive")
    assert policy.decide(spec(effect, requires_approval=needs), ctx(tainted=tainted)).decision \
        is expected


def test_destructive_requires_approval_when_explicitly_enabled() -> None:
    policy = PermissionPolicy(allow_destructive=True)
    decision = policy.decide(spec("destructive", requires_approval=True), ctx())
    assert decision.decision is Decision.REQUIRE_APPROVAL


def test_spec_requirement_is_never_downgraded() -> None:
    s = spec("read_only", requires_approval=True)
    assert BALANCED.decide(s, ctx()).decision is Decision.REQUIRE_APPROVAL


def test_unauthenticated_calls_denied() -> None:
    assert STRICT.decide(spec("read_only"), ctx(authenticated=False)).decision is Decision.DENY


def test_unauthenticated_allowed_only_when_spec_says_so() -> None:
    s = spec("read_only", allow_unauthenticated=True)
    assert STRICT.decide(s, ctx(authenticated=False)).decision is Decision.ALLOW


def test_missing_permission_denied() -> None:
    decision = STRICT.decide(spec("read_only"), ctx(granted=frozenset({"notes:read"})))
    assert decision.decision is Decision.DENY
    assert "notes:write" in decision.reason


def test_disabled_tool_denied() -> None:
    assert STRICT.decide(spec("read_only", enabled=False), ctx()).decision is Decision.DENY
