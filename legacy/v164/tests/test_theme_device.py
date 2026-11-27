"""Personalização (tema, ilha) e adaptação ao aparelho (notebook/desktop, bateria, tela). Sem Qt e sem hardware real."""
from types import SimpleNamespace

import pytest

from core import device_profile as dp
from core import theme


# ------------------------------------------------------------------ tema
def test_defaults_and_invalid_values_are_sanitized(tmp_path):
    path = tmp_path / "p.json"
    assert theme.load(path) == theme.validate(None) == theme.validate(theme.DEFAULTS)
    path.write_text('{"preset": "xyz", "accent": "vermelho", "island": {"position": "meio", "scale": 9, "opacity": "oi"}, "power_mode": "x"}', encoding="utf-8")
    prefs = theme.load(path)
    assert prefs["preset"] == "lima" and prefs["accent"] == "" and prefs["power_mode"] == "auto"
    assert prefs["island"] == {"position": "top-center", "scale": 1.5, "opacity": 1.0}  # escala travada no máximo; opacidade inválida = padrão
    path.write_text("lixo", encoding="utf-8")
    assert theme.load(path)["preset"] == "lima"


def test_update_merges_saves_and_resets(tmp_path):
    path = tmp_path / "p.json"
    theme.update({"preset": "roxo"}, path)
    theme.update({"island": {"scale": 1.3}}, path)
    theme.update({"island": {"position": "bottom-right"}}, path)
    prefs = theme.load(path)
    assert prefs["preset"] == "roxo" and prefs["island"] == {"position": "bottom-right", "scale": 1.3, "opacity": 1.0}
    assert theme.reset(path) == theme.validate(theme.DEFAULTS) and theme.load(path)["preset"] == "lima"


def test_palette_uses_the_preset_and_a_custom_accent_with_readable_text():
    lima = theme.palette(theme.validate({"preset": "lima"}))
    assert lima["accent"] == "#c6f432" and lima["on_accent"] == "#0b0d0c"
    custom = theme.palette(theme.validate({"preset": "roxo", "accent": "#ff8800"}))
    assert custom["accent"] == "#ff8800" and custom["bg"] == theme.PRESETS["roxo"]["bg"]
    assert theme.on_color("#ffe600") == "#0b0d0c" and theme.on_color("#1a237e") == "#ffffff" and theme.on_color("lixo") == "#000000"
    assert set(theme.PRESETS) >= {"lima", "ciano", "roxo", "rosa", "laranja", "claro", "contraste"}
    for colors in theme.PRESETS.values():
        assert set(colors) == {"bg", "card", "line", "text", "dim", "accent", "on_accent"} and all(theme.HEX.match(v) for v in colors.values())


def test_island_position_is_computed_for_every_corner():
    screen, size = (0, 0, 1920, 1040), (580, 244)
    assert theme.island_origin("top-center", screen, size) == (670, 8)
    assert theme.island_origin("top-left", screen, size) == (8, 8) and theme.island_origin("top-right", screen, size) == (1332, 8)
    assert theme.island_origin("bottom-center", screen, size) == (670, 788) and theme.island_origin("bottom-right", screen, size) == (1332, 788)
    assert theme.island_origin("top-center", (100, 50, 800, 600), (900, 700)) == (100, 58)  # maior que a tela: não sai da área
    assert set(theme.POSITION_NAMES) == set(theme.POSITIONS)


@pytest.mark.parametrize("text, expected", [
    ("tema roxo", ("preset", "roxo")), ("mude o tema para claro", ("preset", "claro")), ("tema hud", ("preset", "ciano")), ("tema escuro", ("preset", "lima")),
    ("cor da ilha #FF8800", ("accent", "#ff8800")), ("cor de destaque laranja", ("accent", "#fb923c")),
    ("ilha embaixo", ("position", "bottom-center")), ("ilha em cima à direita", ("position", "top-right")), ("coloque a ilha embaixo na esquerda", ("position", "bottom-left")),
    ("ilha maior", ("scale_step", 0.1)), ("ilha menor", ("scale_step", -0.1)), ("ilha tamanho 120%", ("scale", 1.2)),
    ("transparência 80%", ("opacity", 0.8)), ("opacidade 60", ("opacity", 0.6)),
    ("modo economia", ("power", "eco")), ("modo de desempenho", ("power", "turbo")), ("modo automático", ("power", "auto")),
    ("restaurar o tema padrão", ("reset", None)), ("perfil do dispositivo", ("status", None)),
])
def test_typed_commands_are_understood(text, expected):
    assert theme.parse_command(text) == expected


def test_unrelated_text_is_not_a_command():
    for text in ("abre o chrome", "tema da redação de amanhã", "me fala da ilha de Páscoa", "cor do céu", "oi", "x" * 300):
        assert theme.parse_command(text) is None, text


def test_commands_change_the_saved_prefs(tmp_path):
    path = tmp_path / "p.json"
    theme.apply_command("preset", "roxo", path)
    theme.apply_command("accent", "#12ab34", path)
    assert theme.load(path)["accent"] == "#12ab34"
    theme.apply_command("preset", "rosa", path)  # trocar o tema limpa a cor personalizada
    assert theme.load(path)["accent"] == "" and theme.load(path)["preset"] == "rosa"
    theme.apply_command("scale_step", 0.1, path)
    theme.apply_command("scale_step", 0.1, path)
    assert theme.load(path)["island"]["scale"] == 1.2
    for _ in range(20):
        theme.apply_command("scale_step", -0.1, path)
    assert theme.load(path)["island"]["scale"] == theme.SCALE_RANGE[0]  # nunca some
    theme.apply_command("opacity", 0.1, path)
    assert theme.load(path)["island"]["opacity"] == theme.OPACITY_RANGE[0]  # nunca fica invisível
    theme.apply_command("power", "eco", path)
    assert theme.load(path)["power_mode"] == "eco"


# ------------------------------------------------------------------ aparelho
def fake_psutil(percent=None, plugged=None, ram_gb=16, cpus=8, used=40):
    battery = None if percent is None else SimpleNamespace(percent=percent, power_plugged=plugged)
    return SimpleNamespace(cpu_count=lambda logical=True: cpus, virtual_memory=lambda: SimpleNamespace(total=ram_gb * 1024 ** 3, percent=used),
                           sensors_battery=lambda: battery)


def test_notebook_has_a_battery_desktop_does_not():
    notebook = dp.detect(psutil_module=fake_psutil(80, True))
    desktop = dp.detect(psutil_module=fake_psutil())
    assert dp.kind(notebook) == "notebook" and dp.kind(desktop) == "desktop"
    assert notebook["battery"] == 80 and notebook["ac_power"] is True and desktop["battery"] is None
    assert dp.detect(psutil_module=object())["cpus"] >= 1  # sem sensores: não quebra


def test_power_mode_follows_battery_hardware_and_user_override():
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(80, False))) == "eco"  # notebook na bateria
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(15, None))) == "eco"  # bateria baixa
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(80, True, ram_gb=16, cpus=8))) == "turbo"  # tomada e hardware forte
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(80, True, ram_gb=8, cpus=4))) == "normal"
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(ram_gb=4, cpus=4))) == "eco"  # pouca RAM, mesmo desktop
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(cpus=2))) == "eco"
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(used=92))) == "eco"  # memória quase cheia
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(80, False)), "turbo") == "turbo"  # o usuário manda
    assert dp.power_mode(dp.detect(psutil_module=fake_psutil(ram_gb=16, cpus=8)), "eco") == "eco"


def test_screen_class_and_tuning_scale_the_interface():
    small = dp.detect(screen=(1366, 768, 1.0), psutil_module=fake_psutil())
    medium = dp.detect(screen=(1920, 1080, 1.0), psutil_module=fake_psutil())
    large = dp.detect(screen=(3840, 2160, 1.0), psutil_module=fake_psutil())
    assert [dp.screen_class(i) for i in (small, medium, large)] == ["pequena", "media", "grande"]
    assert dp.tuning("normal", small).island_scale == 0.9 and dp.tuning("normal", medium).island_scale == 1.0 and dp.tuning("normal", large).island_scale == 1.2
    hidpi = dp.detect(screen=(1920, 1080, 1.75), psutil_module=fake_psutil())
    assert dp.tuning("normal", hidpi).island_scale == 1.1  # escala alta do Windows: um pouco maior
    assert dp.screen_class({}) == "media"


def test_eco_mode_polls_less_and_turbo_more():
    eco, normal, turbo = dp.tuning("eco"), dp.tuning("normal"), dp.tuning("turbo")
    assert eco.media_poll_ms > normal.media_poll_ms > turbo.media_poll_ms
    assert eco.animation_interval_ms > normal.animation_interval_ms > turbo.animation_interval_ms
    assert eco.watcher_interval_s > normal.watcher_interval_s > turbo.watcher_interval_s
    assert eco.background_workers is False and normal.background_workers is True
    assert dp.tuning("inexistente").mode == "normal"


def test_power_watcher_reports_only_changes():
    state = {"info": dp.detect(psutil_module=fake_psutil(80, True)), "override": "auto"}
    watcher = dp.PowerWatcher(lambda: state["info"], lambda: state["override"])
    assert watcher.step() == "turbo" and watcher.step() is None
    state["info"] = dp.detect(psutil_module=fake_psutil(80, False))  # tirou da tomada
    assert watcher.step() == "eco" and watcher.step() is None
    state["override"] = "normal"  # o usuário fixou o modo
    assert watcher.step() == "normal"


def test_description_is_a_short_sentence():
    info = dp.detect(screen=(1366, 768, 1.0), psutil_module=fake_psutil(55, False, ram_gb=8, cpus=4))
    text = dp.describe(info, "eco")
    assert "Notebook" in text and "bateria 55% (na bateria)" in text and "1366x768" in text and "economia (automático)" in text
    assert "fixado por você" in dp.describe(info, "turbo", "turbo")
