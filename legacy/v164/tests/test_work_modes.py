from actions import work_modes


def test_mode_requires_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr(work_modes, "_STATE_PATH", tmp_path / "state.json")
    result = work_modes.work_mode("game", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_status_is_read_only(monkeypatch, tmp_path):
    monkeypatch.setattr(work_modes, "_STATE_PATH", tmp_path / "state.json")
    result = work_modes.work_mode("status")
    assert result["ok"] is True
    assert result["active_mode"] is None
    assert not (tmp_path / "state.json").exists()


def test_invalid_mode_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(work_modes, "_STATE_PATH", tmp_path / "state.json")
    result = work_modes.work_mode("overclock", confirmed=True)
    assert result["ok"] is False
    assert "modo desconhecido" in result["error"]
