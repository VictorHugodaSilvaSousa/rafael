from __future__ import annotations

import main


def test_live_conversation_assist_is_disabled_by_default(monkeypatch) -> None:
    monkeypatch.setattr("core.live_runtime_config._load_runtime_config", lambda: {})
    assert main._live_conversation_assist_instruction() == ""


def test_live_conversation_assist_adds_only_requested_guidance(monkeypatch) -> None:
    monkeypatch.setattr(
        "core.live_runtime_config._load_runtime_config",
        lambda: {
            "live_conversation_assist": {
                "adaptive_tone": True,
                "directed_speech_only": True,
            }
        },
    )

    instruction = main._live_conversation_assist_instruction()
    assert "expressed mood" in instruction
    assert "prefer silence" in instruction
    assert "diagnose emotion" in instruction


def test_live_conversation_assist_ignores_invalid_configuration(monkeypatch) -> None:
    monkeypatch.setattr("core.live_runtime_config._load_runtime_config", lambda: {"live_conversation_assist": True})
    assert main._live_conversation_assist_instruction() == ""


def test_live_call_name_instruction_prioritizes_rafael_not_jarvis() -> None:
    instruction = main._live_call_name_instruction("Rafael")

    assert "'Rafael'" in instruction
    assert "clearly directed" in instruction
    assert "Never require" in instruction
    assert "Jarvis" in instruction
