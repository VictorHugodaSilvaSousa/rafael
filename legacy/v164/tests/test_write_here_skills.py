"""Escrever onde a pessoa está, skills dos agentes, botão de parar e filtro de latência (nada real é digitado)."""
import os
import sys
import time

import pytest

from actions.escrever import escrever
from core import focus_target as ft
from core import human_approval
from core.crew_skills import CREW_SKILLS, RAFAEL_SKILLS, seed_rafael_skills, skill_for, with_skill
from core.stark_crew import AGENTS, Latency


def win(title="Claude - Google Chrome", exe="chrome.exe", pid=4242, cls="Chrome_WidgetWin_1", hwnd=77):
    return {"hwnd": hwnd, "title": title, "exe": exe, "pid": pid, "class": cls, "at": time.time()}


@pytest.fixture(autouse=True)
def clean_target():
    ft._last.clear()
    yield
    ft._last.clear()


def test_target_is_the_window_in_front_unless_it_is_rafael(monkeypatch):
    monkeypatch.setattr(ft, "foreground_info", lambda: win())
    assert ft.current_target()["title"].startswith("Claude")
    monkeypatch.setattr(ft, "foreground_info", lambda: win(pid=os.getpid(), title="Rafael - balão"))
    assert ft.current_target() is None  # só o Rafael na frente e nada lembrado
    ft._last.update(win(title="Notas - Bloco de notas"))
    assert ft.current_target()["title"].startswith("Notas")
    ft._last["at"] = time.time() - ft.MAX_AGE_S - 5
    assert ft.current_target() is None  # janela velha não vale


def test_console_taskbar_and_untitled_windows_are_never_targets():
    assert not ft._is_external(win(title="MARK L - Assistente Rafael"))
    assert not ft._is_external(win(cls="Shell_TrayWnd"))
    assert not ft._is_external(win(title=""))
    assert not ft._is_external(None)
    assert ft._is_external(win(title="Rafael, o filme - Chrome"))  # título que só começa com "Rafael" é janela comum


def test_type_here_pastes_into_the_target_and_reports_where(monkeypatch):
    pasted, fronted = [], []
    monkeypatch.setattr(ft, "foreground_info", lambda: win())
    monkeypatch.setattr(ft, "_bring_to_front", lambda hwnd: fronted.append(hwnd) or True)
    out = ft.type_here("Olá, tudo bem?", paste=pasted.append)
    assert out["ok"] and pasted == ["Olá, tudo bem?"] and fronted == [77] and "Claude" in out["message"]


def test_type_here_refuses_login_password_and_unknown_targets(monkeypatch):
    pasted = []
    monkeypatch.setattr(ft, "_bring_to_front", lambda hwnd: True)
    for title in ("Entrar - Banco", "Digite sua senha", "Checkout - Loja", "Bitwarden"):
        monkeypatch.setattr(ft, "foreground_info", lambda t=title: win(title=t))
        assert not ft.type_here("x", paste=pasted.append)["ok"]
    monkeypatch.setattr(ft, "foreground_info", lambda: None)
    assert "Clique no campo" in ft.type_here("x", paste=pasted.append)["message"]
    monkeypatch.setattr(ft, "foreground_info", lambda: win())
    assert not ft.type_here("   ", paste=pasted.append)["ok"]
    monkeypatch.setattr(ft, "_bring_to_front", lambda hwnd: False)
    assert "Não consegui voltar" in ft.type_here("x", paste=pasted.append)["message"]
    assert pasted == []


def test_paste_failure_is_reported_not_raised(monkeypatch):
    monkeypatch.setattr(ft, "foreground_info", lambda: win())
    monkeypatch.setattr(ft, "_bring_to_front", lambda hwnd: True)

    def boom(text):
        raise ModuleNotFoundError("pyautogui")

    out = ft.type_here("oi", paste=boom)
    assert not out["ok"] and "pyautogui" in out["message"]


def test_escrever_aqui_goes_to_the_window_not_to_a_file(tmp_path):
    seen = []
    out = escrever({"destino": "aqui", "text": "Oi!"}, folder=tmp_path, paste_fn=lambda t: seen.append(t) or {"ok": True, "message": "colei"})
    assert out["ok"] and seen == ["Oi!"] and list(tmp_path.iterdir()) == []


def test_escrever_aqui_composes_from_instruction(tmp_path):
    seen = []
    escrever({"destino": "aqui", "instruction": "um bom dia"}, folder=tmp_path, compose=lambda i: "Bom dia!",
             paste_fn=lambda t: seen.append(t) or {"ok": True, "message": "ok"})
    assert seen == ["Bom dia!"]


def test_writing_into_other_windows_needs_approval_but_files_do_not():
    assert human_approval._needs_approval("escrever", {"destino": "aqui", "text": "x"}) == "always"
    assert human_approval._needs_approval("escrever", {"title": "carta", "text": "x"}) == ""
    assert "escrever" in human_approval.GRANT_SCOPES["pc"]


def test_every_agent_has_skills_and_the_best_match_is_chosen():
    assert set(CREW_SKILLS) == set(AGENTS)
    assert skill_for("FAXINA", "organiza meus downloads")["name"] == "organizar-downloads"
    assert skill_for("FAXINA", "limpa o lixo")["name"] == "limpeza-segura"
    assert skill_for("PULSO", "qualquer coisa")["name"] == "diagnosticar-lentidao"  # sem combinação: a primeira dele
    assert skill_for("INEXISTENTE", "x") is None


def test_with_skill_fits_the_goal_limit_and_keeps_the_task():
    long = "limpa " + "x" * 2000
    out = with_skill("FAXINA", long, 640)
    assert len(out) <= 640 and "PROCEDIMENTO" in out and out.startswith("limpa")
    assert with_skill("INEXISTENTE", "faz algo") == "faz algo"


def test_rafael_skills_are_seeded_once_and_hold_no_secrets(tmp_path):
    from core.autonomy import Skills

    store = Skills(tmp_path)
    assert seed_rafael_skills(store) == len(RAFAEL_SKILLS)
    assert seed_rafael_skills(store) == 0
    assert {s["name"] for s in store.list()} >= {"escrever-onde-estou", "abrir-app-confiavel"}


def test_voice_latency_over_a_minute_is_not_recorded(tmp_path):
    lat = Latency(tmp_path)
    for _ in range(3):
        lat.record("voz", 2.0)
        lat.record("code_helper", 120.0)  # ferramenta lenta de verdade continua valendo
    lat.record("voz", 200.0)
    assert lat.stats()["voz"] == {"n": 3, "p50": 2.0, "p90": 2.0} and "code_helper" in lat.stats()


def test_stop_button_calls_back_and_says_it_stopped(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    import ui_mascot

    monkeypatch.setattr(ui_mascot, "SETTINGS_PATH", tmp_path / "m.json")
    app = QApplication.instance() or QApplication(sys.argv)
    stops = []
    widget = ui_mascot.MascotWidget("Rafael", on_send=lambda t: None, on_files=lambda p: None, on_open_panel=lambda: None,
                                    on_toggle_mute=lambda: None, on_quit=lambda: None, on_stop=lambda: stops.append(1))
    widget.show()
    app.processEvents()
    widget.stop.click()
    assert stops == [1] and widget.reply.text() == "Parei."
    widget.close()
