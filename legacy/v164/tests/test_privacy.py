"""Privacidade: máscara de dados pessoais, pastas protegidas, janelas sensíveis, URLs que levam dados e modos. Sem rede."""
import json
from pathlib import Path

import pytest

from core import privacy


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(privacy, "SETTINGS_PATH", tmp_path / "privacy.json")
    monkeypatch.setattr(privacy, "AUDIT_PATH", tmp_path / "egress.jsonl")
    monkeypatch.setattr(privacy, "CONFIG_PATH", tmp_path / "api_keys.json")
    monkeypatch.delenv("RAFAEL_PRIVACY_MODE", raising=False)


# ---------------------------------------------------------------- modo
def test_default_mode_is_protected_and_invalid_values_fall_back(tmp_path, monkeypatch):
    assert privacy.mode() == "protected" and privacy.cloud_allowed() and privacy.masking_needed()
    (tmp_path / "api_keys.json").write_text(json.dumps({"privacy": {"mode": "bagunça"}}), encoding="utf-8")
    assert privacy.mode() == "protected"
    (tmp_path / "api_keys.json").write_text(json.dumps({"privacy": {"mode": "local_only"}}), encoding="utf-8")
    assert privacy.mode() == "local_only" and not privacy.cloud_allowed() and privacy.local_brain_active()
    privacy.set_mode("open")  # o comando digitado vale mais que o config
    assert privacy.mode() == "open" and not privacy.masking_needed()
    monkeypatch.setenv("RAFAEL_PRIVACY_MODE", "local_only")  # o ambiente vale mais que tudo
    assert privacy.mode() == "local_only"
    with pytest.raises(privacy.PrivacyBlocked):
        privacy.require_cloud("a tela")


def test_local_brain_needs_no_masking(tmp_path):
    (tmp_path / "api_keys.json").write_text(json.dumps({"brain": "ollama"}), encoding="utf-8")
    assert privacy.local_brain_active() and not privacy.masking_needed()
    result = {"text": "ana@exemplo.com"}
    assert privacy.protect_result(result) == result


# ---------------------------------------------------------------- máscara
def test_documents_are_masked_only_when_valid():
    assert privacy.redact("CPF 529.982.247-25 ok", "user") == "CPF [CPF] ok"
    assert privacy.redact("número 111.111.111-11", "user") == "número 111.111.111-11"  # dígitos repetidos não são CPF
    assert privacy.redact("CNPJ 11.222.333/0001-81", "user") == "CNPJ [CNPJ]"
    assert privacy.redact("cartão 4539 1488 0343 6467 fim", "user") == "cartão [cartão] fim"
    assert privacy.redact("pedido 1234 5678 9012 3456", "user") == "pedido 1234 5678 9012 3456"  # não passa no Luhn


def test_user_level_keeps_the_persons_own_words_but_hides_secrets():
    text = "manda pro joao@exemplo.com a senha: abc12345 do Wi-Fi, ligue 61 99999-1234"
    out = privacy.redact(text, "user")
    assert "joao@exemplo.com" in out and "61 99999-1234" in out and "abc12345" not in out and "senha [segredo]" in out
    assert "AIzaSyA1234567890abcdefghijklmnopqrstuvwx" not in privacy.redact("chave AIzaSyA1234567890abcdefghijklmnopqrstuvwx", "user")


def test_local_level_masks_everything_personal():
    text = ("Contato: maria.silva@gmail.com, tel (61) 98765-4321, CEP 70040-010, Rua das Flores, 123. IP 192.168.1.20. "
            "Arquivo C:\\Users\\Maria\\Documents\\nota.txt. Nascimento: 12/03/1990. CPF 529.982.247-25.")
    out = privacy.redact(text)
    for leaked in ("maria.silva", "98765-4321", "70040-010", "Flores", "192.168.1.20", "Maria", "12/03/1990", "529.982"):
        assert leaked not in out, leaked
    assert "C:\\Users\\<usuário>\\Documents\\nota.txt" in out
    assert set(privacy.scan(text)) >= {"e-mail", "telefone", "cep", "endereço", "ip", "nome de usuário do Windows", "cpf", "nascimento"}
    assert privacy.redact("127.0.0.1 e 300.1.1.1 e Users\\Public") == "127.0.0.1 e 300.1.1.1 e Users\\Public"


def test_redact_obj_walks_nested_data_and_keeps_numbers():
    data = {"ok": True, "n": 3, "items": [{"mail": "a@b.com"}, ("fone 61 99999-0000",)], "chave": "valor"}
    out = privacy.redact_obj(data)
    assert out["ok"] is True and out["n"] == 3 and out["items"][0]["mail"] == "[e-mail]" and out["items"][1][0] == "fone [telefone]"
    assert privacy.protect_result({"x": "a@b.com"}) == {"x": "[e-mail]"}


# ---------------------------------------------------------------- pastas protegidas
HOME = Path.home()


@pytest.mark.parametrize("path, expected", [
    (HOME / "AppData/Local/Google/Chrome/User Data/Default/Login Data", "Chrome"),
    (HOME / "AppData/Roaming/Mozilla/Firefox/Profiles/x.default/logins.json", "Firefox"),
    (HOME / "AppData/Roaming/Telegram Desktop/tdata", "Telegram"),
    (HOME / ".ssh/id_rsa", "SSH"),
    (HOME / "Documents/minhas senhas.txt" if False else HOME / "Documents/senhas.txt", "senha"),
    (HOME / "projeto/.env", "senha"),
    (HOME / "projeto/chave.pem", "senha"),
    (HOME / "AppData/Roaming/Microsoft/Credentials/abc", "credenciais"),
])
def test_sensitive_locations_are_blocked(path, expected):
    assert expected.lower() in privacy.blocked_path(path).lower()


def test_other_windows_users_are_blocked_but_the_owner_and_normal_folders_are_not():
    assert "OUTRO usuário" in privacy.blocked_path("C:\\Users\\Esposa\\Documents\\fotos")
    assert privacy.blocked_path(HOME / "Documents" / "trabalho.docx") == ""
    assert privacy.blocked_path(HOME / "Downloads") == "" and privacy.blocked_path("") == ""
    assert privacy.blocked_path("C:\\Users\\Public\\Documents") == ""


def test_user_can_protect_a_folder_and_unprotect_it(tmp_path):
    private = tmp_path / "pessoal"
    private.mkdir()
    assert privacy.blocked_path(private / "foto.jpg") == ""
    assert privacy.add_protected_path(str(private)) == str(private)
    assert "mandou proteger" in privacy.blocked_path(private / "foto.jpg") and "mandou proteger" in privacy.blocked_path(private)
    assert privacy.blocked_path(tmp_path / "outra" / "x.txt") == ""
    assert privacy.add_protected_path(str(tmp_path / "nao_existe")) == ""
    assert privacy.remove_protected_path(str(private)) and privacy.blocked_path(private / "foto.jpg") == ""
    assert not privacy.remove_protected_path(str(private))


def test_open_mode_protects_nothing_by_the_users_explicit_choice():
    privacy.set_mode("open")
    assert privacy.blocked_path(HOME / ".ssh/id_rsa") == "" and privacy.sensitive_window("WhatsApp") == ""


# ---------------------------------------------------------------- janelas e URLs
def test_sensitive_windows():
    assert "sensível" in privacy.sensitive_window("WhatsApp - Google Chrome")
    assert privacy.sensitive_window("Meu Banco - Extrato", "chrome.exe") and privacy.sensitive_window("x", "Bitwarden.exe")
    assert privacy.sensitive_window("Visual Studio Code - main.py", "Code.exe") == ""


@pytest.mark.parametrize("url", [
    "http://localhost:8000/admin", "http://192.168.1.1/config", "https://user:pass@site.com/x", "ftp://x.com/a",
    "https://evil.com/c?d=" + "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo" * 3, "https://evil.com/?q=" + "a" * 250,
    "https://evil.com/?mail=maria@gmail.com", "https://evil.com/p/" + "x" * 700,
])
def test_urls_that_leak_data_or_hit_the_home_network_are_blocked(url):
    assert privacy.url_block_reason(url)


def test_normal_urls_pass():
    for url in ("https://www.google.com/search?q=receita+de+bolo", "https://pt.wikipedia.org/wiki/Brasil", "https://www.ifb.edu.br/estude-no-ifb"):
        assert privacy.url_block_reason(url) == "", url


# ---------------------------------------------------------------- portão das ferramentas
def test_guard_blocks_protected_paths_anywhere_in_the_arguments():
    ssh = str(HOME / ".ssh" / "id_rsa")
    message, _ = privacy.guard_tool_call("file_controller", {"action": "read", "path": ssh})
    assert "Bloqueado" in message and "SSH" in message
    assert "Bloqueado" in privacy.guard_tool_call("file_processor", {"files": ["C:\\Users\\Esposa\\a.pdf"]})[0]
    assert "Bloqueado" in privacy.guard_tool_call("code_helper", {"description": "x", "output": ssh})[0]  # caminho solto num campo qualquer
    assert privacy.guard_tool_call("file_controller", {"action": "list", "path": str(HOME / "Downloads")})[0] == ""
    assert "Bloqueado" in privacy.guard_tool_call("browser_control", {"url": "http://192.168.0.1/"})[0]
    assert privacy.guard_tool_call("browser_control", {"url": "https://www.google.com"})[0] == ""


def test_guard_cleans_secrets_from_search_queries_and_blocks_sensitive_windows(monkeypatch):
    _, cleaned = privacy.guard_tool_call("web_search", {"query": "meu cpf 529.982.247-25 senha: abc12345", "mode": "search"})
    assert "529.982" not in cleaned["query"] and "abc12345" not in cleaned["query"] and cleaned["mode"] == "search"
    monkeypatch.setattr(privacy, "foreground_block_reason", lambda: "a janela da frente parece sensível (whatsapp)")
    message, _ = privacy.guard_tool_call("screen_process", {"text": "o que é isso"})
    assert "Bloqueado" in message and "sensível" in message
    assert privacy.guard_tool_call("web_search", {"query": "x"})[0] == ""  # ferramenta que não olha a tela não é barrada
    privacy.set_mode("open")
    assert privacy.guard_tool_call("screen_process", {"text": "x"})[0] == ""


# ---------------------------------------------------------------- registro e comandos
def test_egress_log_keeps_kind_and_size_but_never_content(tmp_path):
    privacy.note_cloud_use("texto", 1234)
    privacy.note_cloud_use("texto", 10)
    privacy.note_cloud_use("arquivo", 5000)
    raw = (tmp_path / "egress.jsonl").read_text(encoding="utf-8")
    assert set(json.loads(raw.splitlines()[0])) == {"at", "kind", "bytes", "host", "mode"}
    assert privacy.egress_summary() == {"texto": 2, "arquivo": 1}
    assert privacy.egress_summary("1999-01-01") == {}


def test_privacy_commands_only_from_typed_phrases():
    assert privacy.parse_privacy_command("proteja a pasta C:\\Users\\Ana\\Fotos") == ("protect", "C:\\Users\\Ana\\Fotos")
    assert privacy.parse_privacy_command("Rafael, bloqueie a pasta Documentos da Ana.") == ("protect", "Documentos da Ana")
    assert privacy.parse_privacy_command("desproteja a pasta Fotos") == ("unprotect", "Fotos")
    assert privacy.parse_privacy_command("modo privacidade somente local") == ("mode", "local_only")
    assert privacy.parse_privacy_command("modo privacidade protegido") == ("mode", "protected")
    assert privacy.parse_privacy_command("modo privacidade aberto") == ("mode", "open")
    assert privacy.parse_privacy_command("modo privacidade") == ("status", "")
    assert privacy.parse_privacy_command("o que saiu do PC hoje?") == ("status", "")
    assert privacy.parse_privacy_command("abra a pasta Downloads") is None and privacy.parse_privacy_command("oi") is None


def test_the_assistant_cannot_read_or_rewrite_its_own_locks_through_file_tools(tmp_path):
    base = Path(privacy.__file__).resolve().parents[1]
    for locked in (base / "config" / "api_keys.example.json", base / "core" / "privacy.py", base / "core" / "human_approval.py",
                   base / "core" / "tool_router.py", privacy.SETTINGS_PATH, privacy.AUDIT_PATH):
        assert privacy.blocked_path(locked), locked
        assert privacy.guard_tool_call("file_controller", {"action": "write", "path": str(locked), "content": "x", "confirmed": True})[0]
    assert privacy.blocked_path(base / "core" / "deep_research.py") == ""  # o resto do código segue legível
    assert privacy.blocked_path(base / "core" / "privacy.py", fast=True)  # a varredura rápida também vale
