"""Ajuda proativa: privacidade, silêncio e aprovação."""
import time

import pytest

from actions import proactive_helper as ph


class Player:
    def __init__(self):
        self.lines = []

    def write_log(self, line):
        self.lines.append(line)


@pytest.mark.parametrize("title, sensitive", [
    ("Nubank - Google Chrome", True), ("Entrar - Gmail", True), ("Bitwarden", True),
    ("Pagamento do pedido", True), ("Navegação InPrivate", True), ("Minecraft 1.21", False),
    ("main.py - Visual Studio Code", False),
])
def test_sensitive_windows_are_never_sent(title, sensitive):
    assert ph.is_sensitive({"title": title, "process": "x.exe"}) is sensitive


def test_ask_skips_sensitive_window_without_capturing(monkeypatch):
    from actions import screen_vision as sv

    monkeypatch.setattr(sv, "active_window", lambda: {"title": "Senha do banco", "process": "chrome.exe"})
    monkeypatch.setattr(sv, "capture_screen", lambda: pytest.fail("não podia capturar"))
    assert ph._ask("", []) == ""


def test_ask_silent_and_comment(monkeypatch):
    from actions import screen_vision as sv

    monkeypatch.setattr(sv, "active_window", lambda: {"title": "Terminal", "process": "wt.exe"})
    monkeypatch.setattr(sv, "capture_screen", lambda: object())
    monkeypatch.setattr(ph, "_audio_snippet", lambda: "")
    monkeypatch.setattr(sv, "describe_with_gemini", lambda image, question="", raw_prompt="": "NADA")
    assert ph._ask("", []) == ""
    monkeypatch.setattr(sv, "describe_with_gemini",
                        lambda image, question="", raw_prompt="": "O teste falhou três vezes. Quer que eu leia o erro?")
    assert ph._ask("", []).startswith("O teste falhou")


def test_audio_only_when_already_listening(monkeypatch):
    from actions import pc_audio

    class Ears:
        active = False

        def transcript(self, seconds):
            return "fala"

    ears = Ears()
    monkeypatch.setattr(pc_audio, "_listener", lambda: ears)
    assert ph._audio_snippet() == ""
    ears.active = True
    assert "fala" in ph._audio_snippet()


def test_loop_comments_once_and_respects_cooldown(monkeypatch):
    answers = iter(["Quer que eu abra o erro?", "Outra dica"])
    monkeypatch.setattr(ph, "_ask", lambda name, recent: next(answers, ""))
    monkeypatch.setattr(ph, "MIN_INTERVAL_S", 0)
    player = Player()
    assert ph.proactive_helper({"action": "start", "interval": 1, "minutes": 1}, player)["ok"]
    assert ph.proactive_helper({"action": "start"}, player)["ok"] is False
    for _ in range(200):
        if any(line.startswith("Rafael:") for line in player.lines):
            break
        time.sleep(0.05)
    time.sleep(1.3)  # um 2º ciclo cairia dentro do cooldown de 180 s
    ph.proactive_helper({"action": "stop"})
    ph._state["thread"].join(timeout=3)
    assert [l for l in player.lines if l.startswith("Rafael:")] == ["Rafael: Quer que eu abra o erro?"]
    assert ph.proactive_helper({"action": "status"})["running"] is False


def test_start_needs_approval_and_is_a_skill():
    from core import human_approval as ha, skill_proxy

    assert ha._needs_approval("proactive_helper", {"action": "start"}) == "always"
    assert ha._needs_approval("proactive_helper", {"action": "stop"}) == ""
    assert "proactive_helper" in skill_proxy.describe_skills("")["skills"]


def test_study_material_from_pasted_text(tmp_path, monkeypatch):
    from actions import study_coach as sc

    monkeypatch.setattr(sc, "_STATE", tmp_path / "study_coach.json")
    result = sc.study_coach({"action": "add_material", "path": "memory/notes/inexistente.txt",
                             "text": "Processos no macOS: launchd...", "topic": "macOS processos"})
    assert result["ok"] is True and result["material"]["name"].startswith("macos_processos")
    assert sc.study_coach({"action": "add_material", "path": "nada.txt"})["ok"] is False
