"""Lembretes: aviso sem dependências, repetição, listar/cancelar, nada toca o Agendador real."""
import ast
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from actions import reminder as r


@pytest.fixture()
def fake_scheduler(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[:2] == ["schtasks", "/Query"]:
            return SimpleNamespace(returncode=0, stdout='"\\JARVISReminder_20991231_235900_abcd","31/12/2099 23:59:00","Pronto"\n'
                                                       '"\\Outra tarefa","N/A","Pronto"\n', stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(r, "_scripts_dir", lambda: tmp_path)
    monkeypatch.setattr(r, "_get_os", lambda: "windows")
    monkeypatch.setattr(r.subprocess, "run", fake_run)
    return calls, tmp_path


def test_windows_notice_needs_no_extra_packages(fake_scheduler):
    calls, folder = fake_scheduler
    out = r.reminder({"in_minutes": 30, "message": "Beber água"})
    assert "Lembrete marcado" in out
    script = next(folder.glob("JARVISReminder_*.py")).read_text(encoding="utf-8")
    ast.parse(script)
    assert "MessageBoxW" in script and "System.Speech" in script and "winsound" in script
    assert "plyer" not in script and "win10toast" not in script and '"msg"' not in script
    assert r._message_from_script(next(folder.glob("JARVISReminder_*.py")).stem) == "Beber água"
    assert "unlink" in script  # único: apaga o script depois


def test_one_shot_task_expires_and_repeat_uses_calendar(fake_scheduler, monkeypatch):
    captured = []
    real_write = r.Path.write_text

    def spy(self, data, *args, **kwargs):
        if self.suffix == ".xml":
            captured.append(data)
        return real_write(self, data, *args, **kwargs)

    monkeypatch.setattr(r.Path, "write_text", spy)
    r.reminder({"in_minutes": 10, "message": "único"})
    r.reminder({"time": "07:30", "repeat": "weekdays", "message": "acordar"})
    one, weekly = captured
    assert "<TimeTrigger>" in one and "<EndBoundary>" in one and "<DeleteExpiredTaskAfter>" in one
    assert "<ScheduleByWeek>" in weekly and "<Friday />" in weekly and "<Saturday />" not in weekly
    assert "DeleteExpiredTaskAfter" not in weekly


def test_time_without_date_rolls_to_tomorrow(fake_scheduler):
    past = (datetime.now() - timedelta(minutes=5)).strftime("%H:%M")
    out = r.reminder({"time": past, "message": "x"})
    assert (datetime.now() + timedelta(days=1)).strftime("%d/%m") in out


def test_validation_messages(fake_scheduler):
    assert "passou" in r.reminder({"date": "2020-01-01", "time": "10:00", "message": "x"})
    assert "in_minutes" in r.reminder({"in_minutes": "abc"})
    assert "repeat" in r.reminder({"time": "10:00", "repeat": "hourly"})
    assert "horário" in r.reminder({"message": "sem hora"})


def test_list_and_cancel(fake_scheduler):
    calls, folder = fake_scheduler
    (folder / "JARVISReminder_20991231_235900_abcd.py").write_text('message = "Prova de cálculo"\n', encoding="utf-8")
    listed = r.list_reminders()
    assert listed == [{"id": "JARVISReminder_20991231_235900_abcd", "next_run": "31/12/2099 23:59:00",
                       "message": "Prova de cálculo"}]
    assert "Prova de cálculo" in r.reminder({"action": "list"})
    assert r.reminder({"action": "cancel", "id": "JARVISReminder_20991231_235900_abcd"}) == "Lembrete cancelado."
    assert not (folder / "JARVISReminder_20991231_235900_abcd.py").exists()
    assert r.cancel_reminder("JARVISReminder_20261103_090000") is True  # formato antigo também


def test_cancel_refuses_other_tasks(fake_scheduler):
    calls, _ = fake_scheduler
    for bad in ("Microsoft\\Windows\\Defrag", "JARVISReminder_x & del", ""):
        assert r.cancel_reminder(bad) is False
    assert not any(c[:2] == ["schtasks", "/Delete"] for c in calls)
