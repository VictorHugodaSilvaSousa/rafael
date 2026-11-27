"""Linha de comando do Rafael.

    rafael --version
    rafael init          # cria dados locais e gera o segredo de login (mostrado uma vez)
    rafael rotate-login  # gera novo segredo e revoga todas as sessões
    rafael check         # valida configuração e banco, sem expor nada na rede
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from rafael import __version__
from rafael.bootstrap import AppContext, build_context
from rafael.config.settings import USER_CONFIG_NAME, default_data_dir, load_settings
from rafael.core.errors import RafaelError
from rafael.security.sessions import LOCAL_USER_ID
from rafael.storage.migrations import current_version


def _out(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _show_secret(secret: str) -> None:
    _out("")
    _out("Segredo de login do dashboard (mostrado apenas agora; guarde num gerenciador de senhas):")
    _out(f"    {secret}")
    _out("Apenas o hash foi salvo. Se perder, rode: rafael rotate-login")


async def _init(ctx: AppContext) -> int:
    if await ctx.sessions.is_initialized():
        _out("Rafael já inicializado. Para gerar novo segredo: rafael rotate-login")
        return 0
    _show_secret(await ctx.sessions.rotate_login_secret())
    return 0


async def _rotate(ctx: AppContext) -> int:
    _show_secret(await ctx.sessions.rotate_login_secret())
    _out("Todas as sessões existentes foram revogadas.")
    return 0


async def _check(ctx: AppContext) -> int:
    version = await current_version(ctx.db)
    initialized = await ctx.sessions.is_initialized()
    s = ctx.settings
    _out(f"rafael {__version__}")
    _out(f"dados:          {s.data_dir}")
    _out(f"schema:         v{version}")
    _out(f"endereço:       {'https' if s.tls_enabled else 'http'}://{s.host}:{s.port}")
    _out(f"perfil:         {s.permission_profile.value}")
    llm: str = s.llm_provider
    if llm != "mock":
        llm += f" ({s.effective_llm_model} em {s.effective_llm_base_url})"
    _out(f"provider LLM:   {llm}")
    _out(f"configuração:   {default_data_dir() / USER_CONFIG_NAME}")
    _out(f"login criado:   {'sim' if initialized else 'não (rode: rafael init)'}")
    return 0


_COMMANDS = {"init": _init, "rotate-login": _rotate, "check": _check}


async def _run(command: str) -> int:
    ctx = build_context(load_settings())
    async with ctx.lifecycle:
        return await _COMMANDS[command](ctx)


def _dev() -> int:
    """Inicializa se necessário e sobe o servidor (comando único de desenvolvimento)."""
    import uvicorn

    from rafael.api.app import create_app

    asyncio.run(_run("init"))
    settings = load_settings()
    ctx = build_context(settings)
    scheme = "https" if settings.tls_enabled else "http"
    _out("")
    _out(f"Rafael rodando em {scheme}://{settings.host}:{settings.port}  (Ctrl+C para parar)")
    config = uvicorn.Config(
        create_app(ctx),
        host=settings.host,
        port=settings.port,
        ssl_certfile=str(settings.tls_certfile) if settings.tls_certfile else None,
        ssl_keyfile=str(settings.tls_keyfile) if settings.tls_keyfile else None,
        log_config=None,  # usa o logging estruturado/redigido do Rafael
        access_log=False,  # o middleware já registra acesso, sem query string
        server_header=False,
        proxy_headers=False,
    )
    uvicorn.Server(config).run()
    return 0


async def _voice_command(args: argparse.Namespace) -> int:
    """``rafael voz importar|listar|usar``: perfis de voz no VoiceStudio local."""
    from rafael.voice.profiles import VoiceSettings
    from rafael.voice.voicestudio import VoiceStudioClient

    ctx = build_context(load_settings())
    async with ctx.lifecycle:
        if ctx.voice is None:
            _out("A voz está desligada (RAFAEL_VOICE_ENABLED=false).")
            return 2
        profiles = ctx.voice.profiles
        if args.acao == "listar":
            items = await profiles.profiles()
            for item in items:
                _out(f"  {item['name']:<20} {item['profile_id']}")
            if not items:
                _out("Nenhum perfil. Crie com: rafael voz importar <arquivo> --nome NOME")
            return 0
        if args.acao == "importar":
            client = ctx.voice.voicestudio or VoiceStudioClient(ctx.settings.voicestudio_url)
            _out(f"Enviando {args.arquivo} ao VoiceStudio para clonar a voz...")
            profile_id = await client.clone_voice(Path(args.arquivo))
            await profiles.save_profile(args.nome, profile_id)
            _out(f"Perfil '{args.nome}' criado ({profile_id}).")
            _out(f"Para usar: rafael voz usar {args.nome}  (ou escolha no painel, aba Voz)")
            return 0
        # usar
        await profiles.update_settings(LOCAL_USER_ID, VoiceSettings(
            tts_engine="voicestudio", profile_name=args.nome))
        _out(f"O Rafael agora fala com a voz '{args.nome}'.")
        return 0


def _voice_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rafael voz", description="Perfis de voz (VoiceStudio)")
    sub = parser.add_subparsers(dest="acao", required=True)
    importar = sub.add_parser("importar", help="cria um perfil clonando a voz de um áudio seu")
    importar.add_argument("arquivo", help="áudio de referência (.wav, .mp3, .flac, .ogg, .m4a)")
    importar.add_argument("--nome", required=True, help="nome do perfil (ex.: rafael)")
    sub.add_parser("listar", help="lista os perfis cadastrados")
    usar = sub.add_parser("usar", help="passa a responder com esse perfil")
    usar.add_argument("nome")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv[:1] == ["voz"]:
            return asyncio.run(_voice_command(_voice_parser().parse_args(argv[1:])))
        parser = argparse.ArgumentParser(prog="rafael", description="Assistente pessoal Rafael")
        parser.add_argument("--version", action="version", version=f"rafael {__version__}")
        parser.add_argument("command", choices=sorted([*_COMMANDS, "dev", "voz"]))
        args = parser.parse_args(argv)
        if args.command == "dev":
            return _dev()
        return asyncio.run(_run(args.command))
    except RafaelError as exc:
        sys.stderr.write(f"erro: {exc.public_message}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
