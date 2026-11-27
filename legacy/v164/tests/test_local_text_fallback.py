import asyncio

import pytest


class _FakeUI:
    def __init__(self):
        self.logs = []
        self.states = []

    def write_log(self, message):
        self.logs.append(str(message))

    def set_state(self, state):
        self.states.append(state)


def test_deterministic_local_reply_handles_greeting_without_backend():
    import main

    # "ola rafael" sozinho virou palavra de ativação ("Sim? Estou ouvindo."); a saudação
    # completa responde a cumprimentos como "bom dia".
    assert main._deterministic_local_reply("ola rafael").startswith("Sim?")
    response = main._deterministic_local_reply("bom dia rafael")
    assert response.startswith("Olá, Alice")
    assert "modo local" in response


def test_deterministic_local_reply_handles_status_without_backend():
    import main

    response = main._deterministic_local_reply("qual o status?")
    assert "disponível" in response
    assert "modo local" in response


def test_local_answer_does_not_call_llm_for_basic_greeting(monkeypatch):
    import main

    monkeypatch.setattr(main, "_local_backend_configured", lambda: False)
    core = object.__new__(main.JarvisLive)
    core.ui = _FakeUI()
    core._asst_name = "Rafael"

    asyncio.run(core._answer_local_text("olá Rafael, bom dia"))
    assert any("Olá, Alice" in line for line in core.ui.logs)


def test_screen_capture_install_request_is_allowlisted(monkeypatch):
    import main

    assert main._is_screen_capture_install_request("instale mss")
    assert main._is_screen_capture_install_request("instale a dependência de captura")
    assert main._is_screen_capture_install_request("instale ela")
    assert not main._is_screen_capture_install_request("instale um programa qualquer")


def test_local_answer_installs_only_screen_capture_dependency(monkeypatch):
    import main
    import core.installer

    monkeypatch.setattr(main, "_local_backend_configured", lambda: False)
    calls = []

    def fake_install(feature, log=None):
        calls.append(feature)
        if log:
            log("SYS: dependência mss instalada.")
        return {"ok": True, "feature": feature, "package": "mss"}

    monkeypatch.setattr(core.installer, "install_optional_dependency", fake_install)
    core = object.__new__(main.JarvisLive)
    core.ui = _FakeUI()
    core._asst_name = "Rafael"

    asyncio.run(core._answer_local_text("instale ela"))
    assert calls == ["screen_capture"]
    assert any("captura de tela está pronta" in line for line in core.ui.logs)


def test_local_answer_reports_missing_backend_for_unknown_request(monkeypatch):
    import main

    monkeypatch.setattr(main, "_local_backend_configured", lambda: False)
    core = object.__new__(main.JarvisLive)
    core.ui = _FakeUI()
    core._asst_name = "Rafael"

    asyncio.run(core._answer_local_text("explique arquitetura hexagonal"))
    assert any("backend local" in line for line in core.ui.logs)


def test_run_keeps_loop_alive_without_gemini_key(monkeypatch):
    async def scenario():
        import main

        monkeypatch.setattr(main, "_get_api_key", lambda: "")
        core = object.__new__(main.JarvisLive)
        core.ui = _FakeUI()

        task = asyncio.create_task(core.run())
        await asyncio.sleep(0)
        assert core.ui.states == ["SLEEPING"]
        assert any("modo texto local" in line for line in core.ui.logs)
        assert not task.done()

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


def test_keep_local_loop_is_idle_until_cancelled():
    async def scenario():
        import main

        task = asyncio.create_task(main._keep_local_loop())
        await asyncio.sleep(0)
        assert not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


def test_local_reply_is_read_only_and_bounded():
    import main

    response = main._deterministic_local_reply("ajuda")
    names = set(main._deterministic_local_reply.__code__.co_names)
    assert "confirmação" in response
    assert len(response) < 300
    assert not {"subprocess", "requests", "write_text", "unlink", "Popen"} & names


def test_local_reply_normalizes_accents_and_case():
    import main

    assert main._deterministic_local_reply("OLÁ RAFAEL")
    assert main._deterministic_local_reply("você está online")
    assert main._deterministic_local_reply("") == ""


def test_local_reply_does_not_echo_unknown_content():
    import main

    secret = "AIza-super-secret"
    assert main._deterministic_local_reply(secret) == ""


if __name__ == "__main__":
    raise SystemExit("execute com pytest")
