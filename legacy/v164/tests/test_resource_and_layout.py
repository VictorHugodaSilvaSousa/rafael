from actions.system_monitor import get_resource_monitor
from actions.context_layout import context_layout


def main():
    result = get_resource_monitor("snapshot")
    assert result["ok"] is True
    assert len(result["samples"]) == 1
    plan = context_layout("plan", "general", False)
    assert plan["ok"] is True
    assert "plan" in plan
    blocked = context_layout("apply", "general", False)
    assert blocked["requires_confirmation"] is True
    print("resource and layout checks passed")


if __name__ == "__main__":
    main()
