"""Pipeline local e leve de produção de conteúdo para jogos.

Reúne assets 2D reais, mapa lógico, presets de partículas e registros de código
por engine. O módulo não instala engines, não executa builds, não baixa arquivos
e exige confirmação explícita antes de criar ou sobrescrever arquivos.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .game_asset_factory import create_game_asset
from .game_environment import game_environment_pack


DEFAULT_ROOT = Path.home() / "Documents" / "RafaelGameProjects"
_KINDS = {"character", "npc", "weapon", "item", "environment", "particle", "key_art"}
_ALIASES = {
    "personagem": "character", "personagens": "character", "hero": "character",
    "npcs": "npc", "cenario": "environment", "cenário": "environment", "map": "environment",
    "particulas": "particle", "partículas": "particle", "vfx": "particle",
    "weapon": "weapon", "arma": "weapon", "weapons": "weapon", "armas": "weapon", "items": "item", "itens": "item", "capa": "key_art",
}


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _slug(value: Any) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", _clean(value, 100).lower()).strip("-") or "asset"


def _engine(value: Any) -> str:
    candidate = _clean(value or "generic", 40).lower()
    aliases = {"godot4": "godot", "godot 4": "godot", "unity3d": "unity", "unity 6": "unity", "ue5": "unreal", "unreal 5": "unreal", "babylon.js": "babylon", "phaser 3": "phaser"}
    candidate = aliases.get(candidate, candidate)
    return candidate if candidate in {"godot", "unity", "unreal", "blender", "babylon", "phaser", "generic"} else "generic"


def _root(args: dict[str, Any]) -> Path:
    supplied = _clean(args.get("project_path") or args.get("workspace_path"), 500)
    root = Path(supplied).expanduser().resolve() if supplied else (DEFAULT_ROOT / _slug(args.get("game_name") or args.get("title") or "rafael_game")).resolve()
    if root == Path(root.anchor):
        raise ValueError("A pasta raiz do sistema não pode ser usada como projeto.")
    return root


def _kinds(args: dict[str, Any]) -> list[str]:
    raw = args.get("assets", args.get("components", []))
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, (list, tuple)):
        raw = []
    result: list[str] = []
    for item in raw[:12]:
        value = _ALIASES.get(_clean(item, 40).lower(), _clean(item, 40).lower())
        if value in _KINDS and value not in result:
            result.append(value)
    return result or ["character", "npc", "weapon", "item", "environment", "particle", "key_art"]


def _asset_specs(args: dict[str, Any], kinds: list[str]) -> list[dict[str, Any]]:
    names = {
        "character": _clean(args.get("character_name") or "personagem-principal", 100),
        "npc": _clean(args.get("npc_name") or "npc-guia", 100),
        "weapon": _clean(args.get("weapon_name") or "arma-principal", 100),
        "item": _clean(args.get("item_name") or "item-coleta", 100),
        "environment": _clean(args.get("environment") or args.get("environment_type") or "cenario-principal", 100),
        "particle": _clean(args.get("particle_name") or "efeito-principal", 100),
        "key_art": _clean(args.get("key_art_name") or "capa-do-projeto", 100),
    }
    game = _clean(args.get("game_name") or args.get("title") or "Rafael Game", 140)
    style = _clean(args.get("art_style") or args.get("style") or "estilizado e legível", 160)
    premise = _clean(args.get("description") or args.get("premise") or "aventura com leitura visual clara", 300)
    specs = []
    for kind in kinds:
        label = names[kind]
        specs.append({"kind": kind, "name": label, "file": f"{_slug(label)}_{kind}.png", "prompt": f"{game}; {premise}; {style}; asset de jogo {kind}: {label}; sem texto dentro da imagem", "width": 960 if kind in {"environment", "key_art"} else 512, "height": 540 if kind in {"environment", "key_art"} else 512})
    return specs


def _atomic_json(path: Path, payload: dict[str, Any], overwrite: bool) -> str:
    if path.exists() and not overwrite:
        return "preservado"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="rafael_game_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
        return "criado"
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass


def _atomic_text(path: Path, content: str, overwrite: bool) -> str:
    if path.exists() and not overwrite:
        return "preservado"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="rafael_game_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content.rstrip() + "\n")
        os.replace(temporary, path)
        return "criado"
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass


def _registry(engine: str, assets: list[dict[str, Any]]) -> tuple[str, str]:
    entries = [{"id": _slug(item["name"]), "kind": item["kind"], "path": item["path"]} for item in assets]
    encoded = json.dumps(entries, ensure_ascii=False, indent=2)
    if engine == "godot":
        return "scripts/generated_content_registry.gd", "class_name RafaelGeneratedContentRegistry\n\nconst ASSETS = " + json.dumps(entries, ensure_ascii=False) + "\n\nstatic func by_kind(kind: String) -> Array:\n    return ASSETS.filter(func(asset): return asset.kind == kind)\n"
    if engine == "unity":
        return "Assets/Scripts/RafaelGeneratedContentRegistry.cs", "using System;\nusing UnityEngine;\n\npublic static class RafaelGeneratedContentRegistry\n{\n    public const string ManifestPath = \"assets/generated/game_production_manifest.json\";\n    // Importe os PNGs no Unity e ligue-os aos prefabs após revisão manual.\n}\n"
    if engine == "unreal":
        return "Content/RafaelGenerated/README.md", "# Conteúdo gerado pelo Rafael\n\nImporte os PNGs de `assets/generated/` no Content Browser e crie os Blueprints/niagara systems depois de revisar `game_production_manifest.json`. Nenhuma alteração automática foi feita no projeto Unreal.\n\n```json\n" + encoded + "\n```\n"
    if engine == "blender":
        return "scripts/generated_content_manifest.json", encoded
    return "src/game/GeneratedContentRegistry.ts", "export type GeneratedGameAsset = { id: string; kind: string; path: string };\n\nexport const GENERATED_ASSETS: GeneratedGameAsset[] = " + encoded + " as const;\n\nexport function assetsByKind(kind: string): GeneratedGameAsset[] {\n  return GENERATED_ASSETS.filter((asset) => asset.kind === kind);\n}\n"


def _validate(root: Path) -> dict[str, Any]:
    manifest_path = root / "assets" / "generated" / "game_production_manifest.json"
    if not manifest_path.exists():
        return {"ok": False, "message": "Nenhum manifesto de produção foi encontrado. Use preview ou create primeiro."}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "message": f"Manifesto inválido: {exc}"}
    missing = [asset.get("path", "") for asset in manifest.get("assets", []) if not (root / asset.get("path", "")).is_file()]
    return {"ok": not missing, "project_path": str(root), "manifest": str(manifest_path), "assets_checked": len(manifest.get("assets", [])), "missing": missing, "message": "Assets e manifesto validados." if not missing else "Há assets ausentes; recrie somente os itens faltantes com confirmação."}


def game_production(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    """Planeja ou cria um lote local de conteúdo de jogo sob confirmação."""
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action") or "status", 30).lower()
    aliases = {"generate": "create", "create_assets": "create", "plan": "preview", "check": "validate"}
    action = aliases.get(action, action)
    if action not in {"status", "preview", "create", "validate"}:
        return {"ok": False, "message": "Ação inválida. Use status, preview, create ou validate."}
    engine = _engine(args.get("engine"))
    try:
        root = _root(args)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    if action == "status":
        return {"ok": True, "local_only": True, "actions": ["status", "preview", "create", "validate"], "asset_types": sorted(_KINDS), "engines": ["godot", "unity", "unreal", "blender", "babylon", "phaser", "generic"], "message": "Gera sob demanda assets 2D, mapa lógico, partículas e registro de importação; criar e sobrescrever exigem confirmação."}
    if action == "validate":
        return _validate(root)
    kinds = _kinds(args)
    specs = _asset_specs(args, kinds)
    output_dir = root / "assets" / "generated"
    preview = {"ok": True, "preview_only": True, "engine": engine, "project_path": str(root), "output_dir": str(output_dir), "assets": [{"kind": item["kind"], "name": item["name"], "path": str(Path("assets/generated") / item["file"]), "size": [item["width"], item["height"]]} for item in specs], "will_create_environment_plan": "environment" in kinds, "message": "Prévia pronta. Nenhum arquivo foi gravado; use create com confirmed=true para gerar o lote."}
    if action == "preview":
        return preview
    if not bool(args.get("confirmed", False)):
        return {**preview, "ok": False, "requires_confirmation": True, "message": "Criar assets, manifestos e registros no projeto exige confirmed=true."}
    overwrite = bool(args.get("overwrite", False))
    results: list[dict[str, Any]] = []
    generated: list[dict[str, Any]] = []
    for item in specs:
        destination = output_dir / item["file"]
        result = create_game_asset(item["prompt"], str(destination), kind=item["kind"], width=item["width"], height=item["height"], overwrite=overwrite, confirmed=True)
        result["kind"] = item["kind"]
        result["name"] = item["name"]
        results.append(result)
        if result.get("ok"):
            generated.append({"kind": item["kind"], "name": item["name"], "path": str(Path("assets/generated") / item["file"]), "metadata": {key: value for key, value in result.items() if key in {"transparent", "sprite_sheet", "atlas", "animations", "recommended", "layers"}}})
    environment_result: dict[str, Any] | None = None
    if "environment" in kinds:
        environment_result = game_environment_pack({"action": "create", "game_name": args.get("game_name") or args.get("title"), "project_path": str(root), "engine": engine, "environment_type": args.get("environment") or args.get("environment_type") or "paisagem", "particle_effects": args.get("particle_effects", []), "performance_profile": args.get("performance_profile") or "lite", "confirmed": True}, player=player)
    manifest = {"schema_version": 1, "game": _clean(args.get("game_name") or args.get("title") or "Rafael Game", 160), "engine": engine, "local_only": True, "assets": generated, "rules": {"network_used": False, "build_executed": False, "manual_engine_import_required": True, "overwrite_requested": overwrite}}
    manifest_path = output_dir / "game_production_manifest.json"
    manifest_status = _atomic_json(manifest_path, manifest, overwrite=overwrite)
    registry_path, registry_content = _registry(engine, generated)
    registry_status = _atomic_text(root / registry_path, registry_content, overwrite=overwrite)
    if player:
        player.write_log(f"[Game production] {len(generated)} assets gerados em {root}")
    return {"ok": bool(generated) and all(item.get("ok") for item in results), "engine": engine, "project_path": str(root), "assets": results, "generated_count": len(generated), "manifest": {"path": str(manifest_path), "status": manifest_status}, "registry": {"path": str(root / registry_path), "status": registry_status}, "environment": environment_result, "message": "Lote de produção gerado localmente. Importe os arquivos na engine após revisar o manifesto; nenhum build, instalação ou download foi executado."}


__all__ = ["game_production"]
