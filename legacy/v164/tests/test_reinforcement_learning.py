from actions import agent_orchestrator as ao


def test_feedback_and_select(tmp_path, monkeypatch):
    root = tmp_path / 'rafael'
    root.mkdir()
    monkeypatch.setattr(ao, '_root', lambda: root)
    assert ao.reinforcement_feedback('strategy_a', 1.0)['ok']
    assert ao.reinforcement_feedback('strategy_b', -1.0)['ok']
    got = ao.reinforcement_select(['strategy_a', 'strategy_b'])
    assert got['ok'] and got['selected'] == 'strategy_a'


def test_reset_requires_confirmation(tmp_path, monkeypatch):
    root = tmp_path / 'rafael'
    root.mkdir()
    monkeypatch.setattr(ao, '_root', lambda: root)
    assert ao.reinforcement_feedback('strategy_a', 1.0)['ok']
    assert ao.reinforcement_reset(False)['requires_confirmation']
    assert ao.reinforcement_reset(True)['ok']
    assert ao.reinforcement_status()['count'] == 0
