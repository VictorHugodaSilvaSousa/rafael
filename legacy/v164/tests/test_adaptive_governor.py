import core.adaptive_governor as ag

def test_reward_loop_and_latency(tmp_path, monkeypatch):
    monkeypatch.setattr(ag, 'ENGINE', tmp_path)
    monkeypatch.setattr(ag, 'REWARD_PATH', tmp_path/'9c2cf436ff3d.json')
    monkeypatch.setattr(ag, 'PENDING_PATH', tmp_path/'pending_rewards.json')
    monkeypatch.setattr(ag, 'ROUTE_PATH', tmp_path/'route_penalties.json')
    ag.register_decision('route-a','decision-a',delay_s=30)
    out=ag.observe_user_feedback('isso está errado')
    assert out['applied'] == 1
    ag.register_decision('route-b','decision-b',delay_s=0.01)
    import time; time.sleep(0.02)
    settled=ag.settle_expired()
    assert settled['settled'] == 1
    slow=ag.penalize_latency('route-a',1.6)
    assert slow['penalized'] is True
