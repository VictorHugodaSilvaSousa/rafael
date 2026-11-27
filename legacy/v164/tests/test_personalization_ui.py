"""Personalização e adaptação na interface: ilha (tema, posição, tamanho, transparência, energia), página Ajustes e frases digitadas."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import device_profile as dp
from core import theme

_APP = None


def qapp():
    """Guarda a QApplication numa variável: sem isso o Python a destrói na hora e o Qt aborta o processo em silêncio."""
    global _APP
    from PyQt6.QtWidgets import QApplication

    _APP = QApplication.instance() or QApplication([])
    return _APP


def device(percent=None, plugged=None, ram_gb=16, cpus=8, screen=(1920, 1080, 1.0)):
    from types import SimpleNamespace

    battery = None if percent is None else SimpleNamespace(percent=percent, power_plugged=plugged)
    fake = SimpleNamespace(cpu_count=lambda logical=True: cpus, virtual_memory=lambda: SimpleNamespace(total=ram_gb * 1024 ** 3, percent=40),
                           sensors_battery=lambda: battery)
    return dp.detect(screen=screen, psutil_module=fake)


@pytest.fixture(autouse=True)
def restore_palette():
    yield
    import ui_island
    import ui_shell

    default = theme.palette(theme.validate(None))
    ui_island.set_palette(default)
    ui_shell.set_palette(default)


def make_island(**kw):
    import ui_island

    qapp()
    return ui_island.Island("Rafael", media_reader=lambda: {}, device_info=kw.pop("device_info", device()), **kw)


# ------------------------------------------------------------------ ilha
def test_island_starts_with_the_saved_theme_and_changes_colors_live():
    import ui_island

    theme.update({"preset": "roxo"})
    island = make_island()
    assert ui_island.LIME == theme.PRESETS["roxo"]["accent"] and theme.PRESETS["roxo"]["accent"] in island.styleSheet()
    theme.update({"accent": "#ff8800"})
    island.apply_prefs()
    assert ui_island.LIME == "#ff8800" and "#ff8800" in island.styleSheet() and ui_island.ON == theme.on_color("#ff8800")
    theme.reset()
    island.apply_prefs()
    assert ui_island.LIME == theme.PRESETS["lima"]["accent"]


def test_island_goes_to_the_chosen_corner_of_the_screen():
    from PyQt6.QtWidgets import QApplication

    island = make_island()
    geo = QApplication.primaryScreen().availableGeometry()
    for position in theme.POSITIONS:
        island.apply_prefs(theme.validate({"island": {"position": position}}))
        expected = theme.island_origin(position, (geo.x(), geo.y(), geo.width(), geo.height()), (island.width(), island.height()))
        assert (island.x(), island.y()) == expected, position
    island.apply_prefs(theme.validate({"island": {"position": "bottom-right"}}))
    island.set_expanded(True)  # aberta continua no mesmo canto e dentro da tela
    assert island.x() + island.width() <= geo.x() + geo.width() and island.y() + island.height() <= geo.y() + geo.height()


def test_island_size_follows_the_screen_unless_the_user_chose_one():
    small = make_island(device_info=device(screen=(1366, 768, 1.0)))
    large = make_island(device_info=device(screen=(3840, 2160, 1.0)))
    assert small._closed[0] < 250 < large._closed[0] and small._open[0] < 580 < large._open[0]  # tela pequena: compacta; grande: ampla
    small.apply_prefs(theme.validate({"island": {"scale": 1.3}}))
    assert small._scale == 1.3 and small._closed == (round(250 * 1.3), round(36 * 1.3))  # o que o usuário escolheu vale mais
    assert "font: 600 14px" in small.styleSheet() or "font: 600 15px" in small.styleSheet()  # fontes acompanham a escala
    assert small.faces["JARVIS"].width() == round(54 * 1.3)


def test_island_transparency_and_hud_only_changes_when_asked():
    island = make_island()
    island.apply_prefs(theme.validate({"island": {"opacity": 0.6}}))
    assert abs(island.windowOpacity() - 0.6) < 0.02
    island.apply_prefs(theme.validate({"island": {"opacity": 0.01}}))  # nunca fica invisível
    assert island.windowOpacity() >= theme.OPACITY_RANGE[0] - 0.02


def test_eco_mode_slows_the_island_down_and_reports_the_tuning():
    seen = []
    island = make_island(device_info=device(80, True))  # notebook na tomada, hardware forte -> desempenho
    island.on_tuning = seen.append
    island.apply_prefs()
    assert island._poll_timer.interval() == dp.tuning("turbo").media_poll_ms and seen[-1].mode == "turbo"
    island.apply_prefs(device=device(80, False))  # tirou da tomada
    assert island._poll_timer.interval() == dp.tuning("eco").media_poll_ms and seen[-1].mode == "eco" and not seen[-1].background_workers
    island.apply_prefs(theme.validate({"power_mode": "turbo"}))  # o usuário fixou desempenho: vence a bateria
    assert seen[-1].mode == "turbo"


def test_power_watcher_inside_the_island_reapplies_when_the_charger_is_unplugged(monkeypatch):
    island = make_island(device_info=device(80, True))
    seen = []
    island.on_tuning = seen.append
    state = {"info": device(80, True)}
    monkeypatch.setattr(island, "_read_device", lambda: state["info"])
    island._power_tick()  # primeira leitura define o modo
    count = len(seen)
    island._power_tick()
    assert len(seen) == count  # nada mudou: não refaz
    state["info"] = device(80, False)
    island._power_tick()
    assert seen[-1].mode == "eco" and island._poll_timer.interval() == dp.tuning("eco").media_poll_ms


# ------------------------------------------------------------------ menu lateral e página Ajustes
def test_settings_page_saves_choices_restyles_the_shell_and_notifies():
    from PyQt6.QtWidgets import QLabel

    import ui_shell

    qapp()
    calls = []
    shell = ui_shell.AppShell(QLabel("home"), "Rafael", on_prefs=lambda: calls.append(1))
    page = shell.pages[6]
    assert isinstance(page, ui_shell.SettingsPage)
    page.preset.setCurrentIndex(page.preset.findData("rosa"))
    assert theme.load()["preset"] == "rosa" and calls and ui_shell.LIME == theme.PRESETS["rosa"]["accent"]
    assert theme.PRESETS["rosa"]["accent"] in shell.styleSheet()
    page.position.setCurrentIndex(page.position.findData("bottom-left"))
    page._change({"island": {"scale": 1.2, "opacity": 0.8}})
    page._change({"accent": "#12ab34"})
    prefs = theme.load()
    assert prefs["island"] == {"position": "bottom-left", "scale": 1.2, "opacity": 0.8} and prefs["accent"] == "#12ab34"
    page.power.setCurrentIndex(page.power.findData("eco"))
    assert theme.load()["power_mode"] == "eco" and "economia" in page.device_lbl.text() and "fixado por você" in page.device_lbl.text()
    page.preset.setCurrentIndex(page.preset.findData("claro"))  # trocar o tema limpa a cor personalizada
    assert theme.load()["accent"] == "" and ui_shell.BG == theme.PRESETS["claro"]["bg"]
    n = len(calls)
    page.findChildren(ui_shell.QPushButton)[-1].click()  # "Restaurar aparência padrão"
    assert theme.load() == theme.validate(theme.DEFAULTS) and len(calls) == n + 1 and page.preset.currentData() == "lima"


# ------------------------------------------------------------------ frases digitadas
class UI:
    muted = True

    def __init__(self):
        self.logs, self.applied = [], 0

    def write_log(self, message):
        self.logs.append(str(message))

    def apply_prefs(self):
        self.applied += 1


def test_typed_phrases_change_the_look_and_the_energy_mode():
    import main

    core = object.__new__(main.JarvisLive)
    core.ui = UI()
    assert core._handle_personalization_command("tema roxo") and theme.load()["preset"] == "roxo" and "Roxo" in core.ui.logs[-1]
    assert core._handle_personalization_command("ilha embaixo à direita") and theme.load()["island"]["position"] == "bottom-right"
    assert core._handle_personalization_command("ilha maior") and theme.load()["island"]["scale"] == 1.1
    assert core._handle_personalization_command("transparência 70%") and theme.load()["island"]["opacity"] == 0.7
    assert core._handle_personalization_command("cor de destaque laranja") and theme.load()["accent"] == "#fb923c"
    assert core._handle_personalization_command("modo economia") and theme.load()["power_mode"] == "eco" and "economia" in core.ui.logs[-1]
    assert core.ui.applied == 6  # cada mudança reaplicou a interface
    assert core._handle_personalization_command("perfil do dispositivo") and "Modo de energia" in core.ui.logs[-1]
    assert core.ui.applied == 6  # status não mexe em nada
    assert core._handle_personalization_command("restaurar o tema padrão") and theme.load() == theme.validate(theme.DEFAULTS)
    assert not core._handle_personalization_command("abre o chrome") and not core._handle_personalization_command("oi")


def test_tuning_adjusts_the_watchers_and_logs_only_real_changes():
    import main

    core = object.__new__(main.JarvisLive)
    core.ui = UI()
    watcher = type("W", (), {"_interval": 15.0})()
    triggers = type("T", (), {"_interval": 20.0})()
    core._meeting, core._trigger_watch = watcher, triggers
    core._apply_tuning(dp.tuning("normal"))
    assert watcher._interval == 15.0 and triggers._interval == 20.0 and core.ui.logs == []  # primeira vez: só registra
    core._apply_tuning(dp.tuning("eco"))
    assert watcher._interval == 45.0 and triggers._interval == 45.0 and "economia" in core.ui.logs[-1]
    core._apply_tuning(dp.tuning("eco"))
    assert len(core.ui.logs) == 1  # mesmo modo: sem aviso repetido
    core._apply_tuning(dp.tuning("turbo"))
    assert watcher._interval == 10.0 and triggers._interval == 20.0  # gatilhos nunca abaixo de 20 s
