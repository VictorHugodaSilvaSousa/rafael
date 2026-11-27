"""Correções: abrir sites pelo nome, voz curta e natural dos agentes, voltar/avançar a mídia de verdade. Sem rede, sem som, sem tela."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


_APP = None


def qapp():
    """Guarda a QApplication numa variável: sem isso o Python a destrói na hora e o Qt aborta o processo em silêncio."""
    global _APP
    from PyQt6.QtWidgets import QApplication

    _APP = QApplication.instance() or QApplication([])
    return _APP

import json

from core import media_keys, now_playing, web_shortcuts
from core.local_voice import clean_for_speech, speakable


# ------------------------------------------------------------------ "abre o google" é um site, não um programa
def test_site_names_resolve_and_unknown_ones_do_not():
    assert web_shortcuts.site_for("Google") == ("google", "https://www.google.com")
    assert web_shortcuts.site_for("o site do YouTube")[1] == "https://www.youtube.com"
    assert web_shortcuts.site_for("a página da Wikipédia") is None or web_shortcuts.site_for("wikipédia")[1].endswith("wikipedia.org")
    assert web_shortcuts.site_for("bloco de notas") is None and web_shortcuts.site_for("") is None
    assert web_shortcuts.site_for("google; rm -rf /") is None  # nada digitado vira endereço: só a lista fixa


def test_open_site_is_honest_about_what_it_can_confirm():
    opened = []
    ok, message = web_shortcuts.open_site("youtube", opener=lambda url: opened.append(url) or True)
    assert ok and opened == ["https://www.youtube.com"] and "Não consigo confirmar" in message
    ok, message = web_shortcuts.open_site("youtube", opener=lambda url: False)
    assert not ok and "NÃO consegui" in message
    assert web_shortcuts.open_site("programa que nao existe") == (False, "")

    def boom(url):
        raise OSError("sem navegador")

    assert not web_shortcuts.open_site("google", opener=boom)[0]


def test_open_app_opens_sites_by_name_but_keeps_real_apps(monkeypatch):
    from actions import open_app as module

    urls = []
    monkeypatch.setattr(web_shortcuts.webbrowser, "open", lambda url: urls.append(url) or True)
    text = module.open_app({"app_name": "Google"})
    assert urls == ["https://www.google.com"] and "navegador padrão" in text
    assert "youtube.com" in module.open_app({"app_name": "o site do YouTube"}) and len(urls) == 2
    # "chrome" continua sendo um programa instalado: não vira site
    assert "google.com" not in str(web_shortcuts.site_for("chrome")) and "chrome" in module._APP_ALIASES


# ------------------------------------------------------------------ voz
def test_speech_text_is_clean_short_and_natural():
    assert clean_for_speech("**Olá**\n\n# título\n`código`") == "Olá título código"
    assert len(clean_for_speech("a" * 5000)) == 1500
    assert speakable("[SEXTA-FEIRA > pessoa] Não há prazos vencendo.") == "Não há prazos vencendo."
    spoken = speakable("code_helper está lento: mediana 10.62s, p90 16.27s. Vale priorizar a rota → depois. Terceira frase.")
    assert "code helper" in spoken and "10,6 segundos" in spoken and "percentil 90" in spoken and "→" not in spoken and "Terceira" not in spoken
    report = "**Relatório da FAXINA — Organização** achei arquivos em C:\\Users\\Ana\\Projeto\\a.txt e https://x.com/y ok=false"
    out = speakable(report)
    assert "*" not in out and "C:\\" not in out and "https" not in out and "arquivo a.txt" in out and "link" in out and "deu erro" in out
    assert " ," not in out and len(speakable("palavra " * 200)) <= 221
    assert speakable("") == ""


def test_agent_profiles_are_natural_not_slow_and_not_extreme():
    from core.agent_voices import PROFILES

    assert all(p["rate"] >= 0 for p in PROFILES.values())  # ninguém fala devagar
    assert all(abs(p["pitch"]) <= 3 for p in PROFILES.values())  # tom extremo distorce a voz
    assert len({(p["pitch"], p["rate"]) for p in PROFILES.values()}) == len(PROFILES)


def test_agent_voice_speaks_only_the_short_version():
    from core.agent_voices import AgentVoices

    said = []

    class Fake:
        speaking = False

        def __init__(self, **profile):
            pass

        def say(self, text):
            said.append(text)
            return True

        def stop(self):
            pass

    pool = AgentVoices(factory=Fake)
    long = "Primeira frase curta. Segunda frase curta. Terceira frase que não deve ser falada. " + "x " * 300
    assert pool.say("JARVIS", long) and said == ["Primeira frase curta. Segunda frase curta."]
    assert pool.say("JARVIS", "   ") is False


# ------------------------------------------------------------------ voltar e avançar de verdade
def make_runner(ok=True, how="seek", log=None):
    def run(script):
        if log is not None:
            log.append(script)
        return json.dumps({"ok": ok, "how": how})
    return run


def test_control_builds_a_safe_script_and_parses_the_answer():
    scripts = []
    assert now_playing.control("seek_back", make_runner(log=scripts)) == {"ok": True, "how": "seek"}
    assert "'seek'" in scripts[0] and "(-10)" in scripts[0]
    now_playing.control("seek_fwd", make_runner(log=scripts))
    assert "(10)" in scripts[1]
    now_playing.control("prev", make_runner(log=scripts))
    assert "'prev'" in scripts[2] and "IsPreviousEnabled" in scripts[2]  # sem faixa anterior, volta ao início do vídeo
    assert now_playing.control("apagar tudo; calc", make_runner()) == {"ok": False, "how": "ação desconhecida"}
    assert not now_playing.control("next", lambda s: "lixo")["ok"] and not now_playing.control("next", lambda s: "")["ok"]


def test_back_button_rewinds_the_video_instead_of_touching_volume(monkeypatch):
    keys = []
    monkeypatch.setattr(media_keys, "_press_windows", lambda vk: keys.append(vk))
    monkeypatch.setattr(media_keys.sys, "platform", "win32")
    monkeypatch.setattr(now_playing, "_run_control", make_runner(ok=True, how="voltou ao inicio"))
    monkeypatch.setattr(now_playing.sys, "platform", "win32")
    result = media_keys.act("prev")
    assert result["ok"] and "inicio" in result["message"].lower() and keys == []  # nenhuma tecla (nada de barra de volume)
    assert media_keys.act("seek_back")["ok"] and keys == []
    # player sem controle de mídia: "anterior" cai na tecla, mas voltar 10 s só avisa
    monkeypatch.setattr(now_playing, "_run_control", make_runner(ok=False, how="este player nao permite avancar ou voltar"))
    assert media_keys.act("prev")["ok"] and keys == [0xB1]
    refused = media_keys.act("seek_back")
    assert not refused["ok"] and "voltar" in refused["message"] and keys == [0xB1]
    monkeypatch.setattr(now_playing, "_run_control", make_runner(ok=False, how="nada tocando"))
    assert media_keys.act("seek_fwd")["message"] == "Nada tocando agora."
    assert media_keys.act("playpause")["ok"] and keys[-1] == 0xB3  # play/pausa continua sendo tecla


def test_island_media_buttons_and_faces(monkeypatch):
    from PyQt6.QtWidgets import QApplication

    import ui_island

    qapp()
    calls = []
    monkeypatch.setattr(media_keys, "act", lambda action: calls.append(action) or {"ok": True, "message": "ok"})
    island = ui_island.Island("Rafael", media_reader=lambda: {})
    for action in ("seek_back", "prev", "playpause", "stop", "next", "seek_fwd"):
        island.press(action).join(timeout=5)
    assert calls == ["seek_back", "prev", "playpause", "stop", "next", "seek_fwd"]
    buttons = {b.text() for b in island.pages.widget(1).findChildren(ui_island.QPushButton)}
    assert {"⏪", "⏮", "⏯", "⏹", "⏭", "⏩"} <= buttons
    assert island.faces["JARVIS"].width() == max(36, round(54 * island._scale))  # o rosto acompanha a escala da ilha


def test_island_shows_what_the_microphone_heard():
    from PyQt6.QtWidgets import QApplication

    import ui_island
    import ui_shell

    qapp()
    assert ui_shell.parse_log("Você (voz): abre o google") == ("user", "abre o google")
    island = ui_island.Island("Rafael", media_reader=lambda: {})
    island.on_log("You: abre o gogle")
    assert island.heard_lbl.text() == "Ouvi: abre o gogle"
    island.on_log("Rafael: Google: mandei abrir.")
    assert island.heard_lbl.text() == "Ouvi: abre o gogle" and "mandei abrir" in island.reply_lbl.text()
