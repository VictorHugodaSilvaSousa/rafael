from __future__ import annotations

from pydantic import SecretStr

from rafael.security.redaction import MAX_STRING_LENGTH, REDACTED, Redactor, fingerprint

# Valores com formato de segredo são montados em runtime para o scanner do repo não acusá-los.
OPENAI_LIKE = "sk-" + "a1B2" * 8
GOOGLE_LIKE = "AIza" + "x" * 35
GITHUB_LIKE = "ghp_" + "Q" * 36
JWT_LIKE = "eyJ" + "a" * 12 + "." + "b" * 12 + "." + "c" * 12


def test_sensitive_keys_are_masked_recursively() -> None:
    data = {
        "api_key": "abc12345",
        "headers": {"Authorization": "Bearer xyz", "Cookie": "sid=1", "Accept": "json"},
        "nested": [{"password": "hunter22"}, {"refresh_token": "t"}],
        "csrf_token": "c",
    }
    out = Redactor().redact(data)
    assert out["api_key"] == REDACTED
    assert out["headers"]["Authorization"] == REDACTED
    assert out["headers"]["Cookie"] == REDACTED
    assert out["headers"]["Accept"] == "json"
    assert out["nested"][0]["password"] == REDACTED
    assert out["nested"][1]["refresh_token"] == REDACTED
    assert out["csrf_token"] == REDACTED


def test_correlation_ids_and_hashes_are_kept() -> None:
    data = {"session_id": "sess_1", "payload_hash": "sha256:ab", "tool_call_id": "tc_1"}
    assert Redactor().redact(data) == data


def test_token_patterns_in_free_text() -> None:
    text = (
        f"key {OPENAI_LIKE} google {GOOGLE_LIKE} gh {GITHUB_LIKE} jwt {JWT_LIKE} "
        "Authorization: Bearer abcdefghijkl123 url https://x.test/?api_key=s3cr3tv4lue&q=1"
    )
    out = Redactor().redact_text(text)
    for secret in (OPENAI_LIKE, GOOGLE_LIKE, GITHUB_LIKE, JWT_LIKE, "abcdefghijkl123",
                   "s3cr3tv4lue"):
        assert secret not in out
    assert "q=1" in out


def test_known_secret_values_are_removed_anywhere() -> None:
    custom = "minha-chave-sem-formato-conhecido"
    redactor = Redactor()
    redactor.register_secret(SecretStr(custom))
    assert custom not in redactor.redact_text(f"falha ao chamar com {custom} no corpo")


def test_short_known_secrets_are_ignored_to_avoid_false_positives() -> None:
    redactor = Redactor(["abc"])
    assert redactor.redact_text("abc") == "abc"


def test_emails_are_masked() -> None:
    out = Redactor().redact_text("contato: fulano.silva@example.com")
    assert "fulano.silva" not in out
    assert "f***@example.com" in out


def test_secretstr_and_bytes() -> None:
    out = Redactor().redact({"x": SecretStr("valor"), "blob": b"\x00\x01"})
    assert out == {"x": REDACTED, "blob": "<bytes len=2>"}


def test_long_strings_are_truncated() -> None:
    out = Redactor().redact_text("a" * (MAX_STRING_LENGTH + 50))
    assert len(out) < MAX_STRING_LENGTH + 30
    assert out.endswith("[truncated 50]")


def test_fingerprint_is_stable_and_hides_content() -> None:
    assert fingerprint("texto privado") == fingerprint("texto privado")
    assert "privado" not in fingerprint("texto privado")
