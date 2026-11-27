from actions.system_monitor import manage_resource_alerts


def test_resource_alerts_require_confirmation():
    result = manage_resource_alerts("start", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_resource_alerts_status_and_lifecycle():
    before = manage_resource_alerts("status")
    assert before["ok"] is True
    started = manage_resource_alerts("start", confirmed=True, interval_seconds=5)
    assert started["ok"] is True
    assert started["running"] is True
    stopped = manage_resource_alerts("stop", confirmed=True)
    assert stopped["ok"] is True
    assert stopped["running"] is False


def test_resource_alerts_bound_interval_and_thresholds():
    result = manage_resource_alerts(
        "start",
        confirmed=True,
        interval_seconds=0.1,
        thresholds={"cpu": 80.0, "ram": 85.0},
    )
    assert result["ok"] is True
    assert result["interval_seconds"] == 5.0
    assert result["thresholds"]["cpu"] == 80.0
    manage_resource_alerts("stop", confirmed=True)


def test_resource_alerts_reject_unknown_action():
    result = manage_resource_alerts("explode")
    assert result["ok"] is False
