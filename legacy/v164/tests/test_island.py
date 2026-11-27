"""Ilha flutuante e leitura do "tocando agora". Sem tela e sem PowerShell real."""
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import now_playing

pytest.importorskip("PyQt6")
from PyQt6.QtWidgets import QApplication

import ui_island

app = QApplication.instance() or QApplication([])


def fake(**kw):
    base = {"app": "Spotify.exe", "title": "Golden Hour", "artist": "Nova Lane", "status": "Playing", "pos": 41, "end": 194}
    return lambda: json.dumps({**base, **kw})


def test_now_playing_parses_and_tolerates_garbage():
    out = now_playing.current(fake())
    assert out == {"playing": True, "title": "Golden Hour", "artist": "Nova Lane", "app": "spotify", "position": 41.0, "duration": 194.0}
    assert now_playing.current(fake(status="Paused"))["playing"] is False
    assert now_playing.current(fake(end=-1e-6))["duration"] == 0.0
    assert now_playing.current(lambda: "{}") == {} and now_playing.current(lambda: "lixo") == {} and now_playing.current(lambda: "") == {}
    assert now_playing.clock(194) == "3:14"


def test_pill_text_prefers_music_then_clock_and_state():
    assert ui_island.pill_text({"title": "Golden Hour", "playing": True}, "IDLE").startswith("♪")
    text = ui_island.pill_text({"title": "x", "playing": False}, "SPEAKING")
    assert "falando" in text and "♪" not in text
    assert ui_island.date_text().count(",") == 1


def test_island_expands_switches_tabs_and_shows_music(monkeypatch):
    sent, keys = [], []
    monkeypatch.setattr("core.media_keys.press", lambda a, sender=None: keys.append(a) or {"ok": True})
    island = ui_island.Island("Rafael", on_send=sent.append, media_reader=fake())
    assert island.width() == ui_island.CLOSED[0] and not island.body.isVisibleTo(island)
    island.set_expanded(True)
    assert island.width() == ui_island.OPEN[0]
    island._set_media(now_playing.current(fake()))
    island.show_tab(1)
    assert island.title_lbl.text() == "Golden Hour" and island.pages.currentIndex() == 1 and island.progress.value() > 0
    island.press("playpause").join(timeout=5)
    island.show_tab(ui_island.TAB_CHAT)
    island.input.setText("toca algo")
    island._send()
    island.on_log("Rafael: pronto, tocando")
    island.on_state("listening")
    assert keys == ["playpause"] and sent == ["toca algo"] and "tocando" in island.reply_lbl.text() and "ouvindo" in island.state_lbl.text()
    island.set_expanded(False)
    assert island.height() == ui_island.CLOSED[1]
    island._set_media({})
    assert island.title_lbl.text() == "Nada tocando"


def test_actions_tab_sends_fills_picks_folder_and_runs_controls():
    sent, calls = [], []
    island = ui_island.Island("Rafael", on_send=sent.append, media_reader=lambda: {}, pick_folder=lambda: "C:/Projetos/app",
                              on_stop=lambda: calls.append("stop"), on_open_panel=lambda: calls.append("panel"),
                              on_toggle_mute=lambda: calls.append("mute"), on_quit=lambda: calls.append("quit"), on_files=calls.append)
    assert len(island._tabs) == 6 and island.pages.count() == 6
    island.run_action("send", "Mostre a prévia")
    assert sent == ["Mostre a prévia"] and island.pages.currentIndex() == ui_island.TAB_CHAT
    island.run_action("fill", "Pesquise a fundo: ")
    assert island.input.text() == "Pesquise a fundo: " and len(sent) == 1  # só preenche, não envia
    island.run_action("folder", "Analise a pasta {path} agora")
    assert sent[-1] == "Analise a pasta C:/Projetos/app agora"
    for kind in ("stop", "panel", "mute", "quit"):
        island.run_action(kind)
    assert calls == ["stop", "panel", "mute", "quit"]
    island._pick_folder = lambda: ""  # cancelou o seletor: nada é enviado
    island.run_action("folder", "x {path}")
    assert len(sent) == 2
    kinds = {k for _, k, _ in ui_island.ACTIONS}
    assert {"folder", "send", "fill", "stop", "panel", "mute", "quit"} <= kinds


def _mouse(kind, button=None):
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent

    button = button or Qt.MouseButton.LeftButton
    return QMouseEvent(kind, QPointF(20, 18), QPointF(20, 18), button, button, Qt.KeyboardModifier.NoModifier)


def test_double_click_closes_but_the_opening_click_does_not():
    from PyQt6.QtCore import QEvent

    island = ui_island.Island("Rafael", media_reader=lambda: {})
    island.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress))  # fechada: um clique abre
    assert island._expanded
    island.mouseDoubleClickEvent(_mouse(QEvent.Type.MouseButtonDblClick))  # o 2º clique do mesmo duplo clique não fecha
    assert island._expanded
    island._opened_at -= 5  # aberta há tempo
    island.mouseDoubleClickEvent(_mouse(QEvent.Type.MouseButtonDblClick))
    assert not island._expanded and island.height() == ui_island.CLOSED[1]
    island.set_expanded(True)
    from PyQt6.QtCore import Qt

    island.mousePressEvent(_mouse(QEvent.Type.MouseButtonPress, Qt.MouseButton.RightButton))  # botão direito também fecha
    assert not island._expanded


def test_auto_close_waits_for_typing_and_mouse():
    island = ui_island.Island("Rafael", media_reader=lambda: {})
    island.set_expanded(True)
    island.input.setText("escrevendo")
    island._maybe_close()
    assert island._expanded  # tem texto: não fecha
    island.input.clear()
    island._maybe_close()
    assert not island._expanded


def test_every_agent_has_a_distinct_face_and_clicking_addresses_it(tmp_path, monkeypatch):
    from PyQt6.QtGui import QImage, QPainter

    import ui_faces

    rendered = {}
    for agent in ui_faces.COLORS:
        image = QImage(60, 60, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        ui_faces.draw_face(painter, agent, 60)
        painter.end()
        rendered[agent] = bytes(image.constBits().asarray(60 * 60 * 4))
    assert len(set(rendered.values())) == len(ui_faces.COLORS)  # nenhum rosto igual ao outro

    island = ui_island.Island("Rafael", media_reader=lambda: {})
    assert set(island.faces) == set(ui_faces.COLORS) and len(island.faces) == 9
    island.faces["EDITH"].click()
    assert island.input.text() == "Edith, " and island.pages.currentIndex() == ui_island.TAB_CHAT
    island.faces["ESCUDO"].set_active(True)
    assert island.faces["ESCUDO"]._active

    monkeypatch.setattr(ui_faces, "ASSETS", tmp_path)
    assert ui_faces.image_for("GRANDE SABIO") is None
    (tmp_path / "grande_sabio.png").write_bytes(b"nao e imagem")  # arquivo inválido: cai no desenho
    assert ui_faces.image_for("GRANDE SABIO") is None


def test_island_stays_behind_other_apps_when_closed_and_comes_forward_when_open():
    island = ui_island.Island("Rafael", media_reader=lambda: {})
    assert not island._topmost and not (island.windowFlags() & ui_island.Qt.WindowType.WindowStaysOnTopHint)
    island.set_expanded(True)
    assert island._topmost and island.windowFlags() & ui_island.Qt.WindowType.WindowStaysOnTopHint
    island.set_expanded(False)
    assert not island._topmost
    island.summon()
    assert island._expanded and island._topmost


def test_goals_tab_lists_running_work_cancels_and_opens_the_delivery(tmp_path):
    entrega = tmp_path / "pitch.md"
    entrega.write_text("# pitch", encoding="utf-8")
    state = {"rows": [
        {"id": "a1", "goal": "preparar o pitch do time", "status": "running", "steps": 3, "report": ""},
        {"id": "b2", "goal": "organizar downloads", "status": "done", "steps": 5, "report": f"Pronto. Salvei em {entrega}"},
        {"id": "c3", "goal": "pesquisar edital", "status": "failed", "steps": 1, "report": "Cota estourada."},
    ]}
    cancelled = []
    island = ui_island.Island("Rafael", media_reader=lambda: {}, list_goals=lambda: state["rows"],
                              cancel_goal=lambda gid: cancelled.append(gid) or True)
    island.show_tab(ui_island.TAB_GOALS)
    assert island.goal_list.count() == 3 and island._tabs[ui_island.TAB_GOALS].text() == "Andamento (1)"
    assert "3 etapa" in island.goal_list.item(0).text() and island.goal_list.item(0).text().startswith("●")
    assert island.goal_list.item(1).text().startswith("✓") and island.goal_list.item(2).text().startswith("✗")
    island.goal_list.setCurrentRow(1)
    assert "Pronto." in island.goal_detail.text()
    island.cancel_selected()  # um objetivo pronto não se cancela
    assert cancelled == [] and "rodando" in island.goal_detail.text()
    island.goal_list.setCurrentRow(0)
    island.cancel_selected()
    assert cancelled == ["a1"] and "Cancelando" in island.goal_detail.text()
    island.goal_list.setCurrentRow(2)
    island.open_selected()
    assert "Cota estourada" in island.goal_detail.text()
    state["rows"] = []
    island._refresh_goals()
    assert island.goal_list.count() == 0 and island._tabs[ui_island.TAB_GOALS].text() == "Andamento" and "Nada em andamento" in island.goal_detail.text()


def test_goals_tab_survives_a_broken_diary():
    def broken():
        raise OSError("disco")

    island = ui_island.Island("Rafael", media_reader=lambda: {}, list_goals=broken)
    island.show_tab(ui_island.TAB_GOALS)
    assert island.goal_list.count() == 0
