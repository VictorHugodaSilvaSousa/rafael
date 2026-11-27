from actions import mobile_handoff

def test_mobile_handoff_roundtrip(tmp_path, monkeypatch):
    target = tmp_path / "handoff.json"
    monkeypatch.setattr(mobile_handoff, "STATE", target)
    result = mobile_handoff.update("mobile", "continuar relatório", {"step": 2})
    assert result["ok"]
    loaded = mobile_handoff.read()["state"]
    assert loaded["source"] == "mobile"
    assert loaded["task"] == "continuar relatório"
    assert loaded["context"]["step"] == 2
