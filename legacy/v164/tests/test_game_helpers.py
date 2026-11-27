"""minecraft_bot (só mundo do próprio usuário) e game_buddy (copiloto que só observa)."""
import json

import pytest

from actions import game_buddy as gb
from actions import minecraft_bot as mb


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(gb, "STATE_PATH", tmp_path / "game_buddy.json")
    monkeypatch.setattr(mb, "BOT_DIR", tmp_path / "mcbot")
    monkeypatch.setattr(mb, "_proc", None)


@pytest.mark.parametrize("host, ok", [
    ("127.0.0.1", True), ("localhost", True), ("192.168.0.20", True), ("10.1.2.3", True), ("172.16.0.5", True),
    ("8.8.8.8", False), ("mc.hypixel.net", False), ("play.example.com", False), ("172.32.0.1", False), ("", False),
])
def test_only_own_or_lan_worlds(host, ok):
    assert mb.host_allowed(host) is ok


def test_start_refuses_public_server_before_anything(monkeypatch):
    monkeypatch.setattr(mb, "_installed", lambda: True)
    monkeypatch.setattr(mb, "_node", lambda: "node")
    result = mb.minecraft_bot({"action": "start", "host": "mc.hypixel.net", "owner": "Victor"})
    assert result["ok"] is False and "seu" in result["message"]


@pytest.mark.parametrize("params", [
    {"owner": ""}, {"owner": "a b"}, {"owner": "Victor", "name": "x"}, {"owner": "Victor", "version": "1.21; calc"},
    {"owner": "Victor", "port": 70000}, {"owner": "Victor", "port": "abc"},
])
def test_start_validates_inputs(monkeypatch, params):
    monkeypatch.setattr(mb, "_installed", lambda: True)
    monkeypatch.setattr(mb, "_node", lambda: "node")
    assert mb.minecraft_bot({"action": "start", **params})["ok"] is False


def test_start_needs_install_first(monkeypatch):
    monkeypatch.setattr(mb, "_node", lambda: "node")
    assert "install" in mb.minecraft_bot({"action": "start", "owner": "Victor"})["message"]


def test_commands_need_running_bot_and_valid_args():
    assert mb.minecraft_bot({"action": "come"})["ok"] is False
    assert mb.minecraft_bot({"action": "formatar"})["ok"] is False


class FakeProc:
    def __init__(self):
        self.sent = []
        self.stdin = self

    def write(self, line):
        self.sent.append(json.loads(line))

    def flush(self):
        pass

    def poll(self):
        return None


def test_commands_are_sanitized_and_sent(monkeypatch):
    proc = FakeProc()
    monkeypatch.setattr(mb, "_proc", proc)
    assert mb.minecraft_bot({"action": "mine", "block": "iron_ore", "count": 999})["ok"]
    assert mb.minecraft_bot({"action": "mine", "block": "iron_ore; rm -rf"})["ok"] is False
    assert mb.minecraft_bot({"action": "goto", "x": 1, "y": 64, "z": "abc"})["ok"] is False
    assert mb.minecraft_bot({"action": "goto", "x": 1, "y": 64, "z": -3})["ok"]
    assert mb.minecraft_bot({"action": "say", "text": "oi" * 500})["ok"]
    assert proc.sent[0] == {"cmd": "mine", "args": {"block": "iron_ore", "count": 64}}
    assert proc.sent[1]["args"] == {"x": 1, "y": 64, "z": -3}
    assert len(proc.sent[2]["args"]["text"]) == 200


def test_game_notes_roundtrip():
    gb.game_buddy({"action": "note_add", "game": "Minecraft", "text": "base: x 120 y 64 z -300"})
    gb.game_buddy({"action": "note_add", "game": "Outro", "text": "boss na fase 3"})
    assert gb.game_buddy({"action": "note_list", "game": "minecraft"})["count"] == 1
    assert gb.game_buddy({"action": "note_list"})["count"] == 2
    assert gb.game_buddy({"action": "note_remove", "game": "minecraft", "text": "base"})["ok"]
    assert gb.game_buddy({"action": "note_list"})["count"] == 1
    assert gb.game_buddy({"action": "note_add", "text": ""})["ok"] is False


def test_tip_uses_vision_and_reports_missing_key(monkeypatch):
    monkeypatch.setattr(gb, "_look", lambda question, game: "Creeper à esquerda.")
    assert gb.game_buddy({"action": "tip", "question": "o que faço?"})["tip"] == "Creeper à esquerda."

    def no_key(question, game):
        raise LookupError

    monkeypatch.setattr(gb, "_look", no_key)
    assert gb.game_buddy({"action": "tip"})["ok"] is False


def test_watch_only_one_at_a_time_and_comments_only_when_useful(monkeypatch):
    class Player:
        def __init__(self):
            self.lines = []

        def write_log(self, line):
            self.lines.append(line)

    answers = iter(["NADA", "Cuidado: lava na frente.", "Cuidado: lava na frente."])
    monkeypatch.setattr(gb, "_look", lambda question, game: next(answers, "NADA"))
    monkeypatch.setattr(gb, "MIN_INTERVAL_S", 0)
    player = Player()
    assert gb.game_buddy({"action": "watch_start", "interval": 1, "minutes": 1}, player)["ok"] is True
    assert gb._watch["thread"] is not None
    assert gb.game_buddy({"action": "watch_start"}, player)["ok"] is False
    import time
    for _ in range(200):
        if sum(line.startswith("Rafael:") for line in player.lines) >= 1:
            break
        time.sleep(0.05)
    gb.game_buddy({"action": "watch_stop"})
    gb._watch["thread"].join(timeout=3)
    comments = [line for line in player.lines if line.startswith("Rafael:")]
    assert comments == ["Rafael: Cuidado: lava na frente."]


def test_starting_the_bot_and_watch_need_human_approval():
    from core import human_approval as ha

    assert ha._needs_approval("minecraft_bot", {"action": "start"}) == "always"
    assert ha._needs_approval("minecraft_bot", {"action": "install"}) == "always"
    assert ha._needs_approval("game_buddy", {"action": "watch_start"}) == "always"
    assert ha._needs_approval("game_buddy", {"action": "note_add"}) == ""


def test_tools_are_in_catalogs():
    from core.tool_catalog import TOOL_DECLARATIONS as full
    for name in ("minecraft_bot", "game_buddy"):
        assert name in {t["name"] for t in full}


def test_game_tools_reachable_through_use_skill():
    from core import skill_proxy

    listed = skill_proxy.describe_skills("")["skills"]
    assert "minecraft_bot" in listed and "game_buddy" in listed


def test_new_commands_and_accented_block_names(monkeypatch):
    proc = FakeProc()
    monkeypatch.setattr(mb, "_proc", proc)
    assert mb.minecraft_bot({"action": "collect", "radius": 999})["ok"]
    assert mb.minecraft_bot({"action": "companion"})["ok"]
    assert mb.minecraft_bot({"action": "scan"})["ok"]
    assert mb.minecraft_bot({"action": "mine", "block": "carvão"})["ok"]
    assert proc.sent[0] == {"cmd": "collect", "args": {"radius": 32}}
    assert mb.minecraft_bot({"action": "mine", "block": "a;b"})["ok"] is False


def test_hints_explain_unsupported_version_and_mods(monkeypatch):
    monkeypatch.setattr(mb, "_proc", None)
    mb._events.clear()
    mb._events.append({"event": "error", "message": "Server version '26.3' is not supported. Latest supported version is '26.1'."})
    mb._events.append({"event": "kicked", "reason": "This server requires NeoForge mods: registry mismatch"})
    hints = mb.minecraft_bot({"action": "events"})["hints"]
    assert any("26.1" in h for h in hints) and any("Forge" in h for h in hints)
    mb._events.clear()
