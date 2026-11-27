"""Rafael no celular (ADB): validação, aprovação, confirmação de app aberto e limites. Usa um celular de mentira, nunca um aparelho real."""
import asyncio
import re
from types import SimpleNamespace

import pytest

from core import human_approval, phone

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 40


class FakeAdb:
    """Imita o adb: lista aparelhos e responde aos comandos de shell que o Rafael usa. Guarda tudo o que foi pedido."""

    def __init__(self, devices="SERIAL1 device usb:1-2 product:p model:Pixel_7 device:d", packages=("com.whatsapp", "com.ubercab", "com.ubercab.eats"),
                 focus="com.whatsapp", monkey="Events injected: 1", png=PNG):
        self.devices, self.packages, self.focus, self.monkey, self.png = devices, packages, focus, monkey, png
        self.shell_log: list[str] = []
        self.calls: list[list[str]] = []

    def __call__(self, cmd, timeout, binary):
        self.calls.append(cmd)
        if cmd[1:3] == ["devices", "-l"]:
            return 0, "List of devices attached\n" + self.devices + "\n", ""
        if "exec-out" in cmd:
            return (0, self.png, "") if binary else (0, "", "")
        command = cmd[cmd.index("shell") + 1]
        self.shell_log.append(command)
        if command.startswith("monkey"):
            return 0, self.monkey, ""
        if "mCurrentFocus" in command:
            return 0, f"  mCurrentFocus=Window{{abc u0 {self.focus}/{self.focus}.Main}}", ""
        if command.startswith("pm list packages"):
            return 0, "\n".join("package:" + p for p in self.packages), ""
        if "getprop ro.product.model" in command:
            return 0, "Pixel 7\n", ""
        if "ro.build.version.release" in command:
            return 0, "14\n", ""
        if command == "dumpsys battery":
            return 0, "Current Battery Service state:\n  AC powered: false\n  USB powered: true\n  level: 64\n", ""
        if "mWakefulness" in command:
            return 0, "mWakefulness=Awake", ""
        return 0, "Starting: Intent", ""


def make(**kw):
    fake = FakeAdb(**kw)
    return phone.Phone(runner=fake, adb="adb"), fake


@pytest.fixture(autouse=True)
def no_grant():
    phone.revoke()
    yield
    phone.revoke()


# ---------------------------------------------------------------- aspas seguras e aparelhos
def test_text_is_quoted_so_nothing_escapes_to_the_phone_shell():
    assert phone.quote("oi") == "'oi'"
    assert phone.quote("it's; reboot #") == "'it'\\''s; reboot #'"
    import shlex

    nasty = "'; rm -rf /sdcard; echo '"
    quoted = phone.quote(nasty)
    assert shlex.split(quoted) == [nasty]  # a shell lê tudo como UM argumento de texto: nada vira comando
    assert shlex.split(phone.quote("a $(reboot) `id` && x")) == ["a $(reboot) `id` && x"]


def test_devices_and_choosing_one():
    adb, _ = make(devices="SERIAL1 device usb:1 model:Pixel_7 device:d\nOUTRO unauthorized usb:2")
    assert adb.devices() == [{"serial": "SERIAL1", "state": "device", "model": "Pixel 7"}, {"serial": "OUTRO", "state": "unauthorized", "model": ""}]
    assert adb.pick() == ("SERIAL1", "")  # só um autorizado: é ele
    assert make(devices="OUTRO unauthorized usb:2")[0].pick()[1].startswith("O celular está conectado, mas falta tocar")
    assert "Nenhum celular conectado" in make(devices="")[0].pick()[1]
    two = make(devices="AAA device model:A\nBBB device model:B")[0].pick()
    assert two[0] is None and "AAA" in two[1] and "BBB" in two[1]
    assert adb.pick("SERIAL1") == ("SERIAL1", "") and adb.pick("NAOEXISTE")[0] is None and adb.pick("x; reboot")[0] is None


def test_missing_adb_explains_how_to_get_it(monkeypatch):
    monkeypatch.setattr(phone, "find_adb", lambda: None)
    serial, why = phone.Phone(runner=FakeAdb()).pick()
    assert serial is None and "platform-tools" in why and "adb" in why
    assert phone.run_action(phone.Phone(runner=FakeAdb()), "devices", {})["ok"] is True  # listar não quebra sem adb


# ---------------------------------------------------------------- abrir app e confirmar
def test_open_app_confirms_it_is_really_on_the_screen():
    adb, fake = make(focus="com.whatsapp")
    result = phone.run_action(adb, "open_app", {"app": "WhatsApp"})
    assert result["ok"] and result["confirmed"] and "confirmado" in result["message"] and fake.shell_log[0].startswith("monkey -p com.whatsapp ")
    adb2, _ = make(focus="com.android.launcher")  # abriu o pedido, mas a tela é outra (bloqueada?)
    result = phone.run_action(adb2, "open_app", {"app": "whatsapp"})
    assert result["ok"] and result["confirmed"] is False and "não confirmei" in result["message"]


def test_open_app_reports_failure_honestly():
    adb, _ = make(monkey="** No activities found to run, monkey aborted.")
    result = phone.run_action(adb, "open_app", {"app": "whatsapp"})
    assert not result["ok"] and "NÃO consegui" in result["message"] and "Não diga que abriu" in result["message"]


def test_unknown_names_are_searched_among_installed_apps():
    adb, fake = make(focus="com.ubercab.eats")
    assert phone.run_action(adb, "open_app", {"app": "uber eats"})["package"] == "com.ubercab.eats"
    ambiguous = phone.run_action(adb, "open_app", {"app": "uber"})  # "uber" existe como alias, vai direto
    assert ambiguous["package"] == "com.ubercab"
    many = phone.run_action(make(packages=("com.foo.camera", "com.bar.camera"))[0], "open_app", {"app": "camera pro"})
    assert not many["ok"] and "Não achei" in many["message"]
    several = phone.run_action(make(packages=("com.foo.banco", "com.bar.banco"))[0], "open_app", {"app": "banco"})
    assert not several["ok"] and "com.foo.banco" in several["message"] and "Diga qual" in several["message"]
    assert not phone.run_action(adb, "open_app", {})["ok"]


def test_a_package_name_with_shell_tricks_never_reaches_the_phone():
    adb, fake = make()
    result = phone.run_action(adb, "open_app", {"app": "com.x; reboot"})
    assert not result["ok"] and not any("reboot" in c for c in fake.shell_log)


# ---------------------------------------------------------------- links, discador, SMS
def test_open_url_validates_and_applies_the_privacy_rules(monkeypatch, tmp_path):
    from core import privacy

    monkeypatch.setattr(privacy, "SETTINGS_PATH", tmp_path / "p.json")
    adb, fake = make()
    assert phone.run_action(adb, "open_url", {"url": "https://www.google.com/search?q=bolo"})["ok"]
    assert "VIEW -d 'https://www.google.com/search?q=bolo'" in fake.shell_log[-1]
    for bad in ("http://192.168.1.1/admin", "javascript:alert(1)", "https://x.com/a b", "https://x.com/'; reboot; '", "https://evil.com/?mail=ana@exemplo.com"):
        before = len(fake.shell_log)
        assert not phone.run_action(adb, "open_url", {"url": bad})["ok"], bad
        assert len(fake.shell_log) == before


def test_dial_and_sms_only_open_the_screens_and_validate_input():
    adb, fake = make()
    ok = phone.run_action(adb, "dial", {"number": "(61) 99999-1234"})
    assert ok["ok"] and "DIAL -d 'tel:61999991234'" in fake.shell_log[-1] and "Toque em ligar" in ok["message"]
    assert not phone.run_action(adb, "dial", {"number": "190; reboot"})["ok"] and not phone.run_action(adb, "dial", {"number": "12"})["ok"]
    sms = phone.run_action(adb, "sms", {"number": "+5561999991234", "text": "Chego às 19h, it's tudo certo"})
    assert sms["ok"] and "smsto:+5561999991234" in fake.shell_log[-1] and "'Chego às 19h, it'\\''s tudo certo'" in fake.shell_log[-1] and "Toque em enviar" in sms["message"]
    assert not phone.run_action(adb, "sms", {"number": "61999991234", "text": ""})["ok"]


def test_alarm_timer_keys_media_volume_brightness_wifi():
    adb, fake = make()
    assert phone.run_action(adb, "alarm", {"hour": 7, "minute": 30, "text": "acordar"})["message"] == "Alarme das 07:30 criado."
    assert "EXTRA" not in fake.shell_log[-1] and "alarm.HOUR 7" in fake.shell_log[-1] and "alarm.MINUTES 30" in fake.shell_log[-1]
    assert not phone.run_action(adb, "alarm", {"hour": 25})["ok"] and not phone.run_action(adb, "alarm", {"hour": "x"})["ok"]
    assert phone.run_action(adb, "timer", {"minutes": 5})["ok"] and "LENGTH 300" in fake.shell_log[-1]
    assert not phone.run_action(adb, "timer", {"seconds": 999999})["ok"]
    phone.run_action(adb, "key", {"key": "home"})
    assert fake.shell_log[-1] == "input keyevent KEYCODE_HOME"
    phone.run_action(adb, "media", {"key": "Próxima"})
    assert fake.shell_log[-1] == "input keyevent KEYCODE_MEDIA_NEXT"
    before = len(fake.shell_log)
    phone.run_action(adb, "volume", {"key": "mais", "times": 3})
    assert fake.shell_log[before:] == ["input keyevent KEYCODE_VOLUME_UP"] * 3
    phone.run_action(adb, "volume", {"key": "mais", "times": 99})
    assert fake.shell_log.count("input keyevent KEYCODE_VOLUME_UP") == 13  # no máximo 10 passos por pedido
    assert not phone.run_action(adb, "key", {"key": "desligar tudo"})["ok"]  # só teclas da lista
    phone.run_action(adb, "brightness", {"level": 50})
    assert "screen_brightness 128" in fake.shell_log[-1]
    assert "svc wifi enable" in (phone.run_action(adb, "wifi", {"state": "on"}) and fake.shell_log[-1])
    assert "svc wifi disable" in (phone.run_action(adb, "wifi", {"state": "off"}) and fake.shell_log[-1])


def test_status_reads_battery_screen_and_model():
    result = phone.run_action(make()[0], "status", {})
    assert result["ok"] and result["battery"] == 64 and result["charging"] and result["screen_on"] and result["model"] == "Pixel 7"
    assert "Pixel 7 (Android 14): bateria 64%, carregando, tela ligada." == result["message"]


def test_screenshot_is_saved_locally_and_only_if_it_is_a_png(tmp_path):
    saved = phone.run_action(make()[0], "screenshot", {}, save_dir=tmp_path)
    assert saved["ok"] and saved["path"].startswith(str(tmp_path)) and open(saved["path"], "rb").read() == PNG and "só no seu PC" in saved["message"]
    assert not phone.run_action(make(png=b"nao e imagem")[0], "screenshot", {}, save_dir=tmp_path)["ok"]


def test_unknown_actions_and_no_device_are_errors_not_crashes():
    assert not phone.run_action(make()[0], "formatar", {})["ok"]
    assert "Nenhum celular" in phone.run_action(make(devices="")[0], "open_app", {"app": "whatsapp"})["message"]


# ---------------------------------------------------------------- aprovação e liberação por tempo
def test_state_changing_actions_ask_but_reading_does_not():
    for action in ("open_app", "open_url", "dial", "sms", "alarm", "timer", "key", "media", "volume", "brightness", "wifi", "screenshot"):
        assert human_approval._needs_approval("phone_control", {"action": action}) == "always", action
    for action in ("devices", "status", "find_app"):
        assert human_approval._needs_approval("phone_control", {"action": action}) == "", action


def test_timed_grant_covers_harmless_actions_but_never_the_screenshot():
    ask = None
    denied = human_approval.gate_tool_call("phone_control", {"action": "open_app", "app": "whatsapp"}, ask)
    assert not denied.allowed  # sem ninguém na frente do PC e sem liberação
    assert phone.parse_grant("libere o celular por 45 minutos") == ("grant", 45.0)
    phone.grant(30)
    assert human_approval.gate_tool_call("phone_control", {"action": "open_app", "app": "whatsapp"}, ask).allowed
    assert human_approval.gate_tool_call("phone_control", {"action": "media", "key": "pausar"}, ask).allowed
    assert not human_approval.gate_tool_call("phone_control", {"action": "screenshot"}, ask).allowed  # print: sempre pergunta
    assert not human_approval.gate_tool_call("send_message", {"receiver": "Ana", "message_text": "oi"}, ask).allowed  # a liberação é só do celular
    phone.revoke()
    assert not human_approval.gate_tool_call("phone_control", {"action": "open_app", "app": "whatsapp"}, ask).allowed


def test_grant_phrases_and_limits():
    assert phone.parse_grant("Rafael, libere o celular") == ("grant", 30.0)
    assert phone.parse_grant("liberar o celular por 2 horas") == ("grant", 120.0)
    assert phone.parse_grant("revogue a liberação do celular") == ("revoke", 0.0)
    assert phone.parse_grant("abra o whatsapp no celular") is None and phone.parse_grant("oi") is None
    assert phone.grant(99999) == phone.MAX_GRANT_MINUTES * 60  # nunca passa de 4 h
    assert 0 < phone.remaining() <= phone.MAX_GRANT_MINUTES * 60
    phone.revoke()
    assert phone.remaining() == 0 and not phone.grant_allows({"action": "open_app"})


def test_approval_dialog_warns_about_personal_data_and_screenshots():
    sms = human_approval.describe_call("phone_control", {"action": "sms", "number": "61999991234", "text": "meu CPF é 529.982.247-25"})
    assert "ATENÇÃO" in sms and "cpf" in sms
    assert "print da tela do celular" in human_approval.describe_call("phone_control", {"action": "screenshot"})


# ---------------------------------------------------------------- ferramenta e roteador
def test_tool_wrapper_returns_result_and_instruction():
    from actions.phone_control import DECLARATION, phone_control

    logs = []
    adb, _ = make()
    result = phone_control({"action": "status"}, player=SimpleNamespace(write_log=logs.append), device=adb)
    assert result["ok"] and "confirmado" in result["instruction"] and logs and logs[0].startswith("[celular] status")
    assert DECLARATION["name"] == "phone_control" and DECLARATION["parameters"]["required"] == ["action"]


def test_tool_is_in_the_catalog_and_router_asks_before_acting_and_blocks_private_urls(monkeypatch):
    import main
    from core import tool_router
    from core.tool_catalog import get_declarations

    assert any(d["name"] == "phone_control" for d in get_declarations(["system_and_security"]))
    calls = []
    monkeypatch.setattr(tool_router, "phone_control", lambda **kw: calls.append(kw["parameters"]) or {"ok": True, "message": "ok"}, raising=False)

    class UI:
        muted = True

        def __init__(self):
            self.asked = []

        def write_log(self, message):
            pass

        def set_state(self, state):
            pass

        def ask_approval(self, text, timeout):
            self.asked.append(text)
            return True

    def run(args):
        core = object.__new__(main.JarvisLive)
        core.ui = UI()
        core.speak_error = lambda *a, **k: None
        response = asyncio.run(core._execute_tool_impl(SimpleNamespace(id="1", name="phone_control", args=args)))
        return response.response["result"], core.ui

    result, ui = run({"action": "open_app", "app": "whatsapp"})
    assert result["ok"] and calls == [{"action": "open_app", "app": "whatsapp"}] and len(ui.asked) == 1 and "phone_control" in ui.asked[0]
    result, ui = run({"action": "open_url", "url": "http://192.168.0.1/"})
    assert result["ok"] is False and "privacidade" in result["message"] and ui.asked == [] and len(calls) == 1
