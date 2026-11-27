"""Aprovação pelo celular: canais concorrentes, pedido cifrado por sessão, resposta única."""
import concurrent.futures
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from core import human_approval as approval

ROOT = Path(__file__).resolve().parents[1]


# ── ask_first_answer ──────────────────────────────────────────────────────────

def _answer_later(answer, delay=0.05):
    def start(text, timeout, future):
        threading.Timer(delay, lambda: approval.resolve(future, answer)).start()
    return start


def _never(text, timeout, future):
    pass


def test_first_channel_to_answer_wins():
    assert approval.ask_first_answer("x", 2, [_never, _answer_later(True)]) is True
    assert approval.ask_first_answer("x", 2, [_answer_later(False, 0.01), _answer_later(True, 0.3)]) is False


def test_no_answer_is_denied_and_closes_channels():
    seen = []

    def start(text, timeout, future):
        seen.append(future)

    started = time.monotonic()
    assert approval.ask_first_answer("x", 0.2, [start]) is False
    assert time.monotonic() - started < 8
    assert seen[0].done() and seen[0].result() is False  # diálogo/cartão é fechado


def test_no_channel_opened_is_denied():
    def broken(text, timeout, future):
        raise RuntimeError("sem tela")
    assert approval.ask_first_answer("x", 1, [broken]) is False


def test_resolve_only_first_answer_counts():
    future = concurrent.futures.Future()
    assert approval.resolve(future, True) is True
    assert approval.resolve(future, False) is False
    assert future.result() is True


def test_router_prefers_combined_channels(monkeypatch):
    import main

    core = object.__new__(main.JarvisLive)

    class UI:
        def start_approval(self, text, timeout, future):
            approval.resolve(future, True)

    core.ui = UI()
    assert core._ask_human_approval("x", 1) is True
    core.ui = SimpleUI = type("SimpleUI", (), {"ask_approval": lambda self, t, s: False})()
    assert core._ask_human_approval("x", 1) is False
    del SimpleUI


# ── servidor do painel ────────────────────────────────────────────────────────

@pytest.fixture()
def server_mod():
    # Só esta parte depende do painel opcional (requirements-dashboard.txt).
    pytest.importorskip("fastapi")
    pytest.importorskip("cryptography")
    import dashboard.server as module
    return module


@pytest.fixture()
def dashboard(server_mod):
    from fastapi.testclient import TestClient

    srv = server_mod.DashboardServer(remote_lan=False, auto_firewall=False)
    srv._register_token("tok", "SESSAO")
    client = TestClient(srv.app, base_url="http://127.0.0.1")
    yield srv, client


def _enc(srv, plain):
    import dashboard.server as server_mod
    return server_mod._encrypt_cbc(srv._aes_key("SESSAO"), plain)


def test_encrypt_roundtrip(server_mod):
    key = server_mod._derive_key("SESSAO")
    assert server_mod._decrypt_cbc(key, server_mod._encrypt_cbc(key, "olá 🚀")) == "olá 🚀"


def test_phone_approval_endpoint_resolves_future_once(dashboard):
    srv, client = dashboard
    future = concurrent.futures.Future()
    srv._approvals["abc"] = {"future": future, "expires": time.time() + 60}
    headers = {"Authorization": "Bearer tok"}
    body = {"enc": _enc(srv, json.dumps({"id": "abc", "decision": "approve"}))}
    assert client.post("/api/approval", json=body, headers=headers).json()["status"] == "ok"
    assert future.result() is True
    assert client.post("/api/approval", json=body, headers=headers).status_code == 410  # uso único


def test_phone_approval_requires_auth_encryption_and_valid_decision(dashboard):
    srv, client = dashboard
    srv._approvals["abc"] = {"future": concurrent.futures.Future(), "expires": time.time() + 60}
    plain = {"id": "abc", "decision": "approve"}
    assert client.post("/api/approval", json={"enc": _enc(srv, json.dumps(plain))}).status_code == 401
    assert client.post("/api/approval", json=plain, headers={"Authorization": "Bearer tok"}).status_code == 400
    bad = {"enc": _enc(srv, json.dumps({"id": "abc", "decision": "sim"}))}
    assert client.post("/api/approval", json=bad, headers={"Authorization": "Bearer tok"}).status_code == 400
    assert not srv._approvals["abc"]["future"].done()


def test_expired_request_is_rejected(dashboard):
    srv, client = dashboard
    future = concurrent.futures.Future()
    srv._approvals["old"] = {"future": future, "expires": time.time() - 1}
    body = {"enc": _enc(srv, json.dumps({"id": "old", "decision": "approve"}))}
    assert client.post("/api/approval", json=body, headers={"Authorization": "Bearer tok"}).status_code == 410
    assert not future.done()


def test_start_approval_sends_encrypted_request_only_to_keyed_clients(server_mod):
    import asyncio

    srv = server_mod.DashboardServer(remote_lan=False, auto_firewall=False)
    srv._register_token("tok", "SESSAO")
    sent = {"keyed": [], "anon": []}

    class FakeWS:
        def __init__(self, name):
            self.name = name

        async def send_json(self, msg):
            sent[self.name].append(msg)

    keyed, anon = FakeWS("keyed"), FakeWS("anon")
    srv._clients = {keyed, anon}
    srv._client_tokens = {keyed: "tok", anon: "sem-sessao"}

    async def scenario():
        srv._loop = asyncio.get_running_loop()
        future = concurrent.futures.Future()
        await asyncio.to_thread(srv.start_approval, "Enviar WhatsApp para Ana: segredo", 30, future)
        await asyncio.sleep(0.05)
        approval.resolve(future, False)
        await asyncio.sleep(0.05)

    asyncio.run(scenario())
    request = sent["keyed"][0]
    assert request["type"] == "approval_request" and "segredo" not in json.dumps(request)
    payload = json.loads(server_mod._decrypt_cbc(srv._aes_key("SESSAO"), request["enc"]))
    assert payload["text"].startswith("Enviar WhatsApp") and payload["expires_in"] == 30
    assert sent["anon"] == [{"type": "approval_closed", "id": payload["id"]}]  # sem chave: nunca recebe o texto
    assert sent["keyed"][-1] == {"type": "approval_closed", "id": payload["id"]}
    assert payload["id"] not in srv._approvals
    assert not any(m.get("type", "").startswith("approval") for m in srv._history)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js não instalado")
def test_phone_javascript_decrypts_what_the_server_encrypts(tmp_path, server_mod):
    """Roda o _decrypt real do app.html com o CryptoJS do painel contra a cifra do servidor."""
    crypto_js = ROOT / "dashboard" / "static" / "crypto-js.min.js"
    if not crypto_js.is_file():
        pytest.skip("crypto-js.min.js não baixado")
    html = (ROOT / "dashboard" / "static" / "app.html").read_text(encoding="utf-8")
    decrypt_fn = re.search(r"    function _decrypt\(b64\) \{.*?\n    \}\n", html, re.S).group(0)
    salt = re.search(r"const _AES_SALT = '([^']+)'", html).group(1)
    key = server_mod._derive_key("SESSAO")
    enc = server_mod._encrypt_cbc(key, json.dumps({"id": "z", "text": "Aprovar? çã"}, ensure_ascii=False))
    script = tmp_path / "check.js"
    script.write_text(
        f"const CryptoJS = require({json.dumps(str(crypto_js))});\n"
        f"const _aesKey = CryptoJS.SHA256('SESSAO' + {json.dumps(salt)});\n"
        f"{decrypt_fn}\nprocess.stdout.write(_decrypt({json.dumps(enc)}) || 'FALHOU');\n",
        encoding="utf-8",
    )
    out = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert json.loads(out.stdout) == {"id": "z", "text": "Aprovar? çã"}
