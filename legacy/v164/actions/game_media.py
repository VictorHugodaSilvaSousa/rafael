"""Geração supervisionada de mídia para projetos de jogos.

O módulo usa o pipeline local existente para criar conceitos visuais e vídeos
simples sob demanda. Não executa código, não baixa modelos e não envia prompts
ou arquivos para a internet. A geração que grava artefatos exige confirmed=True.
Música real não é sintetizada implicitamente: o módulo cria um briefing/licença
para um provedor de áudio configurado pelo usuário.
"""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

from actions.game_asset_factory import create_game_asset
from actions.media_pipeline import create_video

_ROOT = Path(__file__).resolve().parents[1]
_MAX_PROMPT = 800
_MAX_ITEMS = 8
_ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _slug(value: Any) -> str:
    result = re.sub(r"[^a-zA-Z0-9_-]+", "-", _clean(value, 100).lower()).strip("-")
    return result or "projeto-jogo"


def _project_dir(args: dict[str, Any]) -> Path:
    raw = _clean(args.get("project_path") or args.get("workspace_path"), 500)
    if raw:
        return Path(raw).expanduser().resolve()
    return (_ROOT / "memory" / "game_studio" / _slug(args.get("game_name") or args.get("title"))).resolve()


def _media_dir(args: dict[str, Any]) -> Path:
    return _project_dir(args) / "assets" / "generated"


def _items(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return ["key art", "personagem principal", "arena de batalha"]
    result = []
    for item in value[:_MAX_ITEMS]:
        clean = _clean(item, 120)
        if clean:
            result.append(clean)
    return result or ["key art", "personagem principal", "arena de batalha"]


def _prompt(args: dict[str, Any], item: str) -> str:
    game = _clean(args.get("game_name") or args.get("title") or "jogo", 160)
    genre = _clean(args.get("genre") or "aventura", 100)
    style = _clean(args.get("art_style") or "estilizado, legível e otimizado para PC fraco", 180)
    description = _clean(args.get("description") or args.get("premise") or "um mundo com conflito e escolhas", 420)
    return _clean(
        f"Arte conceitual original para o jogo {game}; gênero {genre}; elemento: {item}; "
        f"direção visual: {style}; contexto: {description}; sem logos, sem personagens protegidos e sem copiar obras existentes.",
        _MAX_PROMPT,
    )


def _asset_kind(item: str) -> str:
    value = _clean(item, 120).lower()
    if any(token in value for token in ("personagem", "character", "herói", "heroi", "inimigo", "npc", "sprite", "anima")):
        return "character"
    if any(token in value for token in ("partícula", "particula", "particle", "magia", "fogo", "explos", "efeito", "vfx")):
        return "particle"
    if any(token in value for token in ("cenário", "cenario", "ambiente", "mapa", "arena", "floresta", "cidade", "labirinto", "level")):
        return "environment"
    return "key_art"


def _music_brief(args: dict[str, Any]) -> str:
    game = _clean(args.get("game_name") or args.get("title") or "jogo", 160)
    mood = _clean(args.get("mood") or "aventura com tensão e esperança", 180)
    return (
        f"# Briefing musical — {game}\n\n"
        f"- **Clima:** {mood}\n"
        "- **Formato:** tema original, loopável, com stems separados para exploração, tensão, batalha e vitória.\n"
        "- **Instrumentação:** escolher 2–4 elementos principais e reservar espaço para efeitos do jogo.\n"
        "- **Uso:** menu, exploração, batalha, chefe e vitória; cada faixa deve ter transição limpa.\n"
        "- **Direitos:** confirmar licença comercial e origem dos samples antes de publicar.\n\n"
        "> A geração de áudio real depende de um provedor de música configurado e autorizado. "
        "Este arquivo não baixa nem envia nada automaticamente.\n"
    )


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, prefix="rafael_media_", suffix=".tmp") as handle:
        temp_path = Path(handle.name)
        handle.write(content)
    temp_path.replace(path)


def game_media_pack(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 40).lower()
    provider = _clean(args.get("provider") or "local", 40).lower()
    if provider not in {"local", "configured"}:
        return {"ok": False, "message": "Provedor inválido. Use local ou configured."}
    if action == "status":
        return {
            "ok": True,
            "local_only": provider == "local",
            "actions": ["status", "preview", "generate"],
            "media": ["concept_images", "storyboard_video", "music_brief"],
            "message": "Mídia visual local pode ser criada sob demanda; áudio real requer provedor configurado.",
        }
    if provider == "configured":
        return {
            "ok": False,
            "provider_required": True,
            "message": "Nenhum provedor externo de mídia foi configurado. Use provider=local ou configure um serviço com consentimento.",
        }
    items = _items(args.get("items"))
    output_dir = _media_dir(args)
    manifest = {
        "game": _clean(args.get("game_name") or args.get("title") or "Projeto sem título", 160),
        "engine": _clean(args.get("engine") or "generic", 40),
        "items": [{"name": item, "asset_kind": _asset_kind(item), "prompt": _prompt(args, item)} for item in items],
        "video": bool(args.get("video", False)),
        "music_brief": True,
        "mode": "local",
    }
    if action == "preview":
        return {
            "ok": True,
            "preview_only": True,
            "output_dir": str(output_dir),
            "manifest": manifest,
            "message": "Prévia pronta; nenhuma mídia foi gravada.",
        }
    if action != "generate":
        return {"ok": False, "message": "Ação inválida. Use status, preview ou generate."}
    if not bool(args.get("confirmed", False)):
        return {"ok": False, "requires_confirmation": True, "message": "Gerar e gravar mídia exige confirmed=true após revisar a prévia."}
    output_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    image_paths: list[str] = []
    assets: list[dict[str, Any]] = []
    overwrite = bool(args.get("overwrite", False))
    for index, item in enumerate(items, 1):
        asset_kind = _asset_kind(item)
        destination = output_dir / f"{index:02d}_{asset_kind}_{_slug(item)}.png"
        result = create_game_asset(
            prompt=_prompt(args, item),
            output_path=str(destination),
            kind=asset_kind,
            width=args.get("width", 960),
            height=args.get("height", 540),
            overwrite=overwrite,
            confirmed=True,
        )
        if not result.get("ok"):
            return {"ok": False, "created": created, "message": result.get("message", "Falha ao criar imagem.")}
        created.append(str(destination))
        image_paths.append(str(destination))
        assets.append({key: value for key, value in result.items() if key != "message"})
    video_path = None
    if bool(args.get("video", False)):
        video_destination = output_dir / "storyboard.mp4"
        video_result = create_video(
            prompt=_clean(args.get("description") or args.get("premise") or "storyboard de jogo", _MAX_PROMPT),
            output_path=str(video_destination),
            image_paths=image_paths,
            seconds=args.get("seconds", 6.0),
            fps=args.get("fps", 12),
            width=args.get("width", 960),
            height=args.get("height", 540),
            overwrite=overwrite,
            confirmed=True,
        )
        if video_result.get("ok"):
            video_path = str(video_destination)
            created.append(video_path)
        else:
            manifest["video_error"] = video_result.get("message", "Vídeo indisponível")
    music_path = output_dir / "music_brief.md"
    _write_text(music_path, _music_brief(args))
    created.append(str(music_path))
    manifest["created"] = created
    manifest["assets"] = assets
    _write_text(output_dir / "media_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    _write_text(output_dir / "game_assets.json", json.dumps({"schema": 1, "assets": assets}, ensure_ascii=False, indent=2))
    return {
        "ok": True,
        "generated": True,
        "mode": "local",
        "files": created,
        "assets": assets,
        "video": video_path,
        "music": "brief_only",
        "message": "Pacote visual criado localmente. O briefing musical foi salvo; nenhuma chamada externa foi feita.",
    }


__all__ = ["game_media_pack"]
