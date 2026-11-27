"""HUD mascote: balão mostra só as falas, envia texto e anexos, avatar fica ancorado."""
import sys

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtWidgets import QApplication  # noqa: E402

import ui_mascot  # noqa: E402


@pytest.fixture()
def mascot(tmp_path, monkeypatch):
    monkeypatch.setattr(ui_mascot, "SETTINGS_PATH", tmp_path / "ui_mascot.json")  # nunca grava no memory/ real
    app = QApplication.instance() or QApplication(sys.argv)
    calls = {"sent": [], "files": [], "panel": 0, "mute": 0, "quit": 0}
    widget = ui_mascot.MascotWidget(
        "Rafael", on_send=calls["sent"].append, on_files=calls["files"].append,
        on_open_panel=lambda: calls.__setitem__("panel", calls["panel"] + 1),
        on_toggle_mute=lambda: calls.__setitem__("mute", calls["mute"] + 1),
        on_quit=lambda: calls.__setitem__("quit", calls["quit"] + 1),
    )
    widget.show()
    app.processEvents()
    yield widget, calls
    widget.close()


@pytest.mark.parametrize("line, shown", [
    ("Rafael: Olá, **Alice**!", "Olá, Alice!"),
    ("Rafael (objetivo, 6s): Terminei o `relatório`.", "Terminei o relatório."),
    ("SYS: microfone detectado", "microfone detectado"),
    ("You: oi", ""),
    ("[Computer] click", ""),
])
def test_clean_reply(line, shown):
    assert ui_mascot.clean_reply(line, "Rafael") == shown


def test_long_replies_are_cut_only_at_a_high_limit():
    assert len(ui_mascot.clean_reply("Rafael: " + "a" * 2000)) == 2000
    assert len(ui_mascot.clean_reply("Rafael: " + "a" * 9000)) == ui_mascot.MAX_BALLOON_CHARS


def test_paragraphs_survive():
    assert ui_mascot.clean_reply("Rafael: um\n\n\n\ndois  três") == "um\n\ndois três"


def test_full_text_stays_in_balloon_and_scrolls(mascot):
    widget, _ = mascot
    text = " ".join(f"palavra{n}" for n in range(300))
    widget.on_log("Rafael: " + text)
    assert widget.reply.text() == text  # nada cortado
    assert widget.reply.height() <= ui_mascot.REPLY_MAX_HEIGHT
    assert widget.reply.verticalScrollBar().maximum() > 0  # o resto aparece rolando


def test_send_and_reply(mascot):
    widget, calls = mascot
    widget.input.setText("  que horas são?  ")
    widget.input.returnPressed.emit()
    assert calls["sent"] == ["que horas são?"] and widget.input.text() == "" and widget.reply.text() == "…"
    widget.on_log("You: que horas são?")
    assert widget.reply.text() == "…"
    widget.on_log("Rafael: São 10 horas.")
    assert widget.reply.text() == "São 10 horas."
    widget.input.returnPressed.emit()  # vazio não envia
    assert len(calls["sent"]) == 1


def test_attach_files(mascot, tmp_path):
    widget, calls = mascot
    paths = []
    for name in ("a.pdf", "b.png", "c.txt", "d.csv"):
        path = tmp_path / name
        path.write_text("x", encoding="utf-8")
        paths.append(str(path))
    widget.set_files(paths + [str(tmp_path / "nao_existe.txt")])
    assert calls["files"][0][:4] == paths
    assert widget.files.text() == "📎 a.pdf, b.png, c.txt +1" and widget.files.isVisible()
    widget.set_files([str(tmp_path / "nao_existe.txt")])
    assert len(calls["files"]) == 1


def test_avatar_stays_put_when_balloon_toggles(mascot):
    widget, _ = mascot
    def anchor():
        return widget.mapToGlobal(widget.avatar.geometry().bottomRight())
    before = anchor()
    widget.toggle_balloon()
    assert not widget.balloon.isVisible() and anchor() == before
    widget.on_log("Rafael: " + "texto longo " * 30)
    assert widget.balloon.isVisible() and anchor() == before


def test_state_changes_ring_color(mascot):
    widget, _ = mascot
    widget.on_state("THINKING")
    assert widget.avatar._ring.name() == ui_mascot.STATE_COLORS["THINKING"]
    widget.on_state("qualquer")
    assert widget.avatar._ring.name() == ui_mascot.STATE_COLORS["SLEEPING"]


def test_snaps_to_nearest_edge_after_drag_and_remembers(mascot, tmp_path):
    widget, _ = mascot
    area = widget._area()
    widget.move(area.left() + 5, area.top() + 50)  # "jogado" perto da esquerda
    widget.snap_to_edge()
    assert widget._side == "left" and widget.x() == area.left() + ui_mascot.EDGE_GAP
    assert ui_mascot.load_dock()["side"] == "left"
    widget.move(area.right() - widget.width() - 5, area.top() + 50)
    widget.snap_to_edge()
    assert widget._side == "right" and widget.x() + widget.width() - 1 == area.right() - ui_mascot.EDGE_GAP
    assert ui_mascot.load_dock()["side"] == "right"


def test_never_leaves_the_screen_even_with_a_tall_balloon(mascot):
    widget, _ = mascot
    area = widget._area()
    widget.move(area.left() - 500, area.top() - 500)  # fora da tela
    widget._clamp()
    assert widget.x() >= area.left() and widget.y() >= area.top()
    widget.on_log("Rafael: " + "texto longo " * 200)
    assert widget.y() >= area.top() and widget.y() + widget.height() <= area.bottom() + 2


def test_left_dock_keeps_avatar_anchored(mascot):
    widget, _ = mascot
    widget._dock("left")
    before = widget._corner()
    widget.toggle_balloon()
    widget.on_log("Rafael: " + "texto " * 40)
    assert widget._corner() == before


def test_corrupt_dock_file_is_harmless(tmp_path, monkeypatch):
    bad = tmp_path / "x.json"
    bad.write_text("{quebrado", encoding="utf-8")
    monkeypatch.setattr(ui_mascot, "SETTINGS_PATH", bad)
    assert ui_mascot.load_dock() == {"side": "right", "bottom": None}
