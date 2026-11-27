"""Modo segundo plano: avisos proativos e início com o Windows (registro simulado)."""
import sys
from datetime import date, datetime

import pytest

from actions import autostart, study_tools, work_toolkit
from core import background_nudges as bn


@pytest.fixture()
def nudges(tmp_path, monkeypatch):
    monkeypatch.setattr(bn, "STATE_PATH", tmp_path / "nudges.json")
    monkeypatch.setattr(work_toolkit, "STATE_PATH", tmp_path / "work.json")
    monkeypatch.setattr(work_toolkit, "_today", lambda: date(2026, 11, 13))
    monkeypatch.setattr(study_tools, "due_count", lambda: 0)
    return tmp_path


NOON = datetime(2026, 11, 13, 12, 0)


def test_quiet_hours_give_nothing(nudges):
    work_toolkit.work_toolkit({"action": "deadline_add", "title": "TCC", "date": "hoje"})
    assert bn.collect(datetime(2026, 11, 13, 23, 0)) == [] and bn.collect(datetime(2026, 11, 13, 6, 0)) == []


def test_deadline_nudge_once_per_day(nudges):
    work_toolkit.work_toolkit({"action": "deadline_add", "title": "TCC", "date": "hoje"})
    work_toolkit.work_toolkit({"action": "deadline_add", "title": "Velho", "date": "2026-11-01"})
    first = bn.collect(NOON)
    assert len(first) == 1 and "TCC (hoje)" in first[0] and "1 atrasado" in first[0]
    assert bn.collect(NOON) == []
    assert len(bn.collect(datetime(2026, 11, 14, 12, 0))) == 1  # dia seguinte avisa de novo


def test_cards_nudge_needs_five(nudges, monkeypatch):
    monkeypatch.setattr(study_tools, "due_count", lambda: 4)
    assert bn.collect(NOON) == []
    monkeypatch.setattr(study_tools, "due_count", lambda: 7)
    assert "7 flashcards" in bn.collect(NOON)[0]


def test_nothing_to_say(nudges):
    assert bn.collect(NOON) == []


class FakeReg:
    HKEY_CURRENT_USER, REG_SZ, KEY_SET_VALUE = "HKCU", 1, 2
    store: dict = {}

    class _Key:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def OpenKey(self, *a): return self._Key()
    CreateKey = OpenKey

    def QueryValueEx(self, key, name):
        if name not in self.store:
            raise FileNotFoundError
        return self.store[name], 1

    def SetValueEx(self, key, name, _r, _t, value): self.store[name] = value

    def DeleteValue(self, key, name): del self.store[name]


@pytest.fixture()
def reg(monkeypatch):
    fake = FakeReg()
    fake.store = {}
    monkeypatch.setattr(autostart, "_winreg", lambda: fake)
    return fake


def test_autostart_cycle(reg, monkeypatch, tmp_path):
    (tmp_path / ".venv" / "Scripts").mkdir(parents=True)
    (tmp_path / ".venv" / "Scripts" / "pythonw.exe").write_text("x")
    (tmp_path / "main.py").write_text("x")
    monkeypatch.setattr(autostart, "ROOT", tmp_path)
    assert autostart.autostart({"action": "status"})["enabled"] is False
    assert autostart.autostart({"action": "enable"})["enabled"] is True
    assert reg.store[autostart.VALUE_NAME].endswith('main.py" --background')
    assert autostart.autostart({"action": "status"})["enabled"] is True
    assert autostart.autostart({"action": "disable"})["enabled"] is False and not reg.store
    assert autostart.autostart({"action": "disable"})["ok"]
    assert autostart.autostart({"action": "xyz"})["ok"] is False


def test_enable_without_venv_fails(reg, monkeypatch, tmp_path):
    monkeypatch.setattr(autostart, "ROOT", tmp_path)
    assert autostart.autostart({"action": "enable"})["ok"] is False and not reg.store


def test_autostart_needs_approval():
    from core.human_approval import ALWAYS_ASK
    assert ALWAYS_ASK["autostart"] == frozenset({"enable", "disable"})
