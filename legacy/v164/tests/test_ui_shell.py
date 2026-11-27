"""Casca da interface: chat com agentes, arquivos e controle de música. Roda sem tela (offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import media_keys

pytest.importorskip("PyQt6")
from PyQt6.QtWidgets import QApplication, QLabel

import ui_shell

app = QApplication.instance() or QApplication([])


def test_parse_log_roles():
    assert ui_shell.parse_log("You: oi rafael") == ("user", "oi rafael")
    assert ui_shell.parse_log("Rafael: claro!", "Rafael") == ("ai", "claro!")
    assert ui_shell.parse_log("SYS: microfone ligado")[0] == "sys"


def test_list_dir_folders_first_and_hides_dotfiles(tmp_path):
    (tmp_path / "b.txt").write_text("x")
    (tmp_path / "a").mkdir()
    (tmp_path / ".oculto").write_text("x")
    assert [r[0] for r in ui_shell.list_dir(tmp_path)] == ["a", "b.txt"]
    assert ui_shell.list_dir(tmp_path / "nada") == []


def test_media_keys_send_the_right_key_and_reject_unknown():
    sent = []
    assert media_keys.press("pausar", sent.append)["ok"] and sent == [0xB3]
    assert media_keys.press("stop", sent.append)["action"] == "stop" and sent[-1] == 0xB2
    assert not media_keys.press("dancar", sent.append)["ok"]
    assert not media_keys.press("next", lambda vk: (_ for _ in ()).throw(OSError("x")))["ok"]


def test_chat_shows_user_ai_and_agents_without_duplicates(monkeypatch):
    sent = []
    page = ui_shell.ChatPage(sent.append, "Rafael")
    page.input.setText("oi")
    page.send()
    page.on_log("You: oi")  # eco do log: não duplica
    page.on_log("Rafael: olá")
    assert sent == ["oi"] and len(page.findChildren(ui_shell.Bubble)) == 2

    class Board:
        rows = [{"id": 1, "from": "EDITH", "to": "todos", "text": "velho"}]

        def recent(self, n):
            return self.rows

    board = Board()
    monkeypatch.setattr("core.stark_crew.crew", lambda: type("C", (), {"board": board})())
    page.poll_board()  # primeira passada só marca o que já existia
    board.rows = board.rows + [{"id": 2, "from": "ESCUDO", "to": "JARVIS", "text": "alerta novo"}, {"id": 3, "from": "pessoa", "to": "x", "text": "meu"}]
    page.poll_board()
    texts = [b.findChildren(QLabel)[-1].text() for b in page.findChildren(ui_shell.Bubble)]
    assert any("alerta novo" in t for t in texts) and not any("meu" == t for t in texts)
    page.address("GRANDE SABIO")
    assert page.input.text() == "Grande Sabio, "


def test_shell_builds_with_all_pages_and_forwards_logs():
    shell = ui_shell.AppShell(QLabel("home"), "Rafael", on_send=lambda t: None)
    assert shell.stack.count() == 7
    shell.on_log("Rafael: pronto")
    for index in range(7):
        shell.show_page(index)
    assert len(shell.chat.findChildren(ui_shell.Bubble)) == 1


def test_files_page_lists_and_analyzes(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "requirements.txt").write_text("pytest\n")
    page = ui_shell.FilesPage()
    page.go(tmp_path)
    assert page.items.count() == 2
    page.analyze()
    assert "Python" in page.report.text()
