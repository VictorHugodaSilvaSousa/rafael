"""Fluxo completo da fundação com uma chave configurada: ela nunca aparece nos logs."""

from __future__ import annotations

import io
import logging
from pathlib import Path

from rafael.bootstrap import build_context
from rafael.config.settings import load_settings
from rafael.core.logging import bind_context, configure_logging, get_logger


async def test_api_key_and_login_secrets_never_reach_logs(tmp_path: Path) -> None:
    api_key = "sk-" + "Pz4" * 10
    settings = load_settings(_env_file=None, data_dir=tmp_path / "d", llm_api_key=api_key,
                             log_level="DEBUG")
    ctx = build_context(settings, configure_logs=False)
    stream = io.StringIO()
    configure_logging(level="DEBUG", redactor=ctx.redactor, stream=stream)
    try:
        async with ctx.lifecycle:
            secret = await ctx.sessions.rotate_login_secret()
            login = await ctx.sessions.login(secret)
            log = get_logger("flow")
            with bind_context(correlation_id="cor_x", session_id=login.session_id):
                log.info("settings", settings=settings.model_dump())
                log.info("provider_call", authorization=f"Bearer {api_key}",
                         cookie=f"rafael_session={login.session_token}")
                log.debug(f"retry with key {api_key}")
                logging.getLogger("httpx").error("GET https://api.test/?key=%s", api_key)
                try:
                    raise ConnectionError(f"provider rejected {api_key}")
                except ConnectionError:
                    log.exception("provider_failed")
            await ctx.audit.recent()
    finally:
        configure_logging(level="WARNING")

    output = stream.getvalue()
    assert output, "esperava logs capturados"
    for value in (api_key, secret, login.session_token, login.csrf_token):
        assert value not in output
    assert "cor_x" in output
