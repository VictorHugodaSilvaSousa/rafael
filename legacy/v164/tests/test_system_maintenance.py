from actions.system_maintenance import cleanup, maintenance_action


def test_cleanup_requires_confirmation():
    result = cleanup(["C:/definitely-not-a-real-path"], confirmed=False)
    assert result["requires_confirmation"] is True


def test_status_is_diagnostic_only():
    result = maintenance_action("status")
    assert "idle" in result
    assert "power" in result


def test_unknown_action_is_safe():
    result = maintenance_action("not-a-real-action")
    assert result["ok"] is False


if __name__ == "__main__":
    test_cleanup_requires_confirmation()
    test_status_is_diagnostic_only()
    test_unknown_action_is_safe()
    print("system maintenance tests passed")
