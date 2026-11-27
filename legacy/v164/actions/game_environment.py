"""Criação local e supervisionada de ambientes para jogos.

Gera planos, mapas lógicos, prévias SVG e perfis de partículas importáveis. O
módulo não executa código, não instala engines, não baixa assets e só grava após
``confirmed=True``. Foi pensado para preservar o perfil Lite do Rafael.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import random
import re
import tempfile
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_MAX_TEXT = 900
_MAX_ITEMS = 20
_ENGINES = {"godot", "unity", "unreal", "phaser", "babylon", "babylon.js", "blender", "generic"}
_ENVIRONMENTS = {"paisagem", "cidade", "masmorra", "labirinto", "arena", "interior", "caverna", "floresta", "generic"}
_PALETTES = {
    "paisagem": {"floor": "#81B64C", "wall": "#2F6E3C", "accent": "#6EB5FF", "label": "Gramado"},
    "cidade": {"floor": "#9AA6B2", "wall": "#3E4B59", "accent": "#E7BF69", "label": "Rua"},
    "masmorra": {"floor": "#596274", "wall": "#202938", "accent": "#FFB95A", "label": "Pedra"},
    "labirinto": {"floor": "#D0BE8A", "wall": "#465B3D", "accent": "#E85F5F", "label": "Caminho"},
    "arena": {"floor": "#A86A50", "wall": "#522D32", "accent": "#F2D36B", "label": "Arena"},
    "interior": {"floor": "#B89C76", "wall": "#5B3A2E", "accent": "#6EB5FF", "label": "Piso"},
    "caverna": {"floor": "#5B526A", "wall": "#272236", "accent": "#74D7D1", "label": "Rocha"},
    "floresta": {"floor": "#78A74F", "wall": "#254C32", "accent": "#B9DC72", "label": "Trilha"},
    "generic": {"floor": "#7896B5", "wall": "#263E59", "accent": "#6EE7B7", "label": "Área"},
}
_TILE_COLORS = {"W": "wall", "F": "floor", "S": "accent", "E": "accent", "T": "wall", "R": "wall", "B": "wall"}


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _slug(value: Any) -> str:
    result = re.sub(r"[^a-zA-Z0-9_-]+", "-", _clean(value, 100).lower()).strip("-")
    return result or "projeto-jogo"


def _items(value: Any, default: list[str]) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return list(default)
    result = [_clean(item, 150) for item in value[:_MAX_ITEMS] if _clean(item, 150)]
    return result or list(default)


def _engine(value: Any) -> str:
    candidate = _clean(value or "generic", 30).lower()
    return candidate if candidate in _ENGINES else "generic"


def _environment(value: Any) -> str:
    candidate = _clean(value or "paisagem", 30).lower()
    aliases = {"cenario": "paisagem", "cenário": "paisagem", "landscape": "paisagem", "maze": "labirinto", "dungeon": "masmorra", "cave": "caverna", "forest": "floresta"}
    candidate = aliases.get(candidate, candidate)
    return candidate if candidate in _ENVIRONMENTS else "generic"


def _positive_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _project_dir(args: dict[str, Any]) -> Path:
    raw = _clean(args.get("project_path") or args.get("workspace_path"), 500)
    if raw:
        return Path(raw).expanduser().resolve()
    return (_ROOT / "memory" / "game_studio" / _slug(args.get("game_name") or args.get("title"))).resolve()


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="rafael_environment_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass


def _dimensions(args: dict[str, Any], environment: str) -> tuple[int, int]:
    preset = _clean(args.get("map_size") or "medium", 20).lower()
    values = {"small": (17, 11), "medium": (25, 15), "large": (33, 19)}
    width, height = values.get(preset, values["medium"])
    if environment == "labirinto":
        width = width if width % 2 else width + 1
        height = height if height % 2 else height + 1
    return width, height


def _seed(args: dict[str, Any], environment: str) -> int:
    material = f"{_clean(args.get('game_name') or args.get('title'), 180)}|{environment}|{_clean(args.get('biome'), 100)}"
    return int(hashlib.sha256(material.encode("utf-8")).hexdigest()[:12], 16)


def _maze(width: int, height: int, seed: int) -> list[list[str]]:
    grid = [["W" for _ in range(width)] for _ in range(height)]
    rng = random.Random(seed)
    stack = [(1, 1)]
    grid[1][1] = "S"
    directions = [(0, 2), (2, 0), (0, -2), (-2, 0)]
    while stack:
        x, y = stack[-1]
        candidates = []
        for dx, dy in directions:
            nx, ny = x + dx, y + dy
            if 1 <= nx < width - 1 and 1 <= ny < height - 1 and grid[ny][nx] == "W":
                candidates.append((nx, ny, x + dx // 2, y + dy // 2))
        if not candidates:
            stack.pop()
            continue
        nx, ny, middle_x, middle_y = rng.choice(candidates)
        grid[middle_y][middle_x] = "F"
        grid[ny][nx] = "F"
        stack.append((nx, ny))
    grid[height - 2][width - 2] = "E"
    return grid


def _open_layout(width: int, height: int, environment: str, seed: int) -> list[list[str]]:
    rng = random.Random(seed)
    grid = [["F" for _ in range(width)] for _ in range(height)]
    for x in range(width):
        grid[0][x] = grid[height - 1][x] = "W"
    for y in range(height):
        grid[y][0] = grid[y][width - 1] = "W"
    obstacle = {"paisagem": "T", "floresta": "T", "cidade": "B", "caverna": "R", "masmorra": "R", "arena": "R", "interior": "B", "generic": "R"}.get(environment, "R")
    density = 0.12 if environment in {"paisagem", "floresta"} else 0.08
    for y in range(2, height - 2):
        for x in range(2, width - 2):
            if rng.random() < density and not (abs(x - 2) + abs(y - 2) < 5):
                grid[y][x] = obstacle
    grid[1][1] = "S"
    grid[height - 2][width - 2] = "E"
    return grid


def _grid(args: dict[str, Any], environment: str) -> list[list[str]]:
    width, height = _dimensions(args, environment)
    seed = _seed(args, environment)
    return _maze(width, height, seed) if environment == "labirinto" else _open_layout(width, height, environment, seed)


def _layout_data(args: dict[str, Any], environment: str) -> dict[str, Any]:
    grid = _grid(args, environment)
    width, height = _dimensions(args, environment)
    zones = _items(args.get("zones"), ["entrada", "exploração", "desafio", "recompensa", "saída"])
    return {
        "schema_version": 1,
        "game": _clean(args.get("game_name") or args.get("title") or "Projeto sem título", 180),
        "environment_type": environment,
        "biome": _clean(args.get("biome") or environment, 120),
        "perspective": _clean(args.get("perspective") or "terceira pessoa", 80),
        "dimensions": {"tiles_x": width, "tiles_y": height, "tile_size": _positive_int(args.get("tile_size"), 32, 8, 256)},
        "legend": {"W": "parede/limite", "F": "piso caminhável", "S": "spawn inicial", "E": "saída/meta", "T": "vegetação", "R": "rocha/obstáculo", "B": "estrutura"},
        "zones": zones,
        "grid": ["".join(row) for row in grid],
        "rules": {"keep_spawn_clear": True, "keep_exit_clear": True, "no_runtime_generation": True, "manual_review_required": True},
    }


def _particle_data(args: dict[str, Any], environment: str) -> dict[str, Any]:
    defaults = {
        "paisagem": ["folhas ao vento", "poeira leve", "brilho solar"],
        "floresta": ["folhas ao vento", "vagalumes", "névoa baixa"],
        "cidade": ["poeira urbana", "vapor de bueiro", "faíscas distantes"],
        "masmorra": ["poeira de pedra", "brasas", "névoa baixa"],
        "labirinto": ["poeira leve", "faíscas de pista", "névoa baixa"],
        "arena": ["poeira de impacto", "brasas", "faíscas de habilidade"],
        "interior": ["poeira leve", "fumaça de vela", "brilho de janela"],
        "caverna": ["poeira mineral", "gotas", "brilho de cristal"],
        "generic": ["poeira leve", "brilho ambiental"],
    }
    requested = _items(args.get("particle_effects"), defaults.get(environment, defaults["generic"]))
    profile = _clean(args.get("performance_profile") or "lite", 30).lower()
    total_cap = 96 if profile in {"lite", "ultra_lite"} else 180
    effects = []
    for index, name in enumerate(requested[:8], 1):
        cap = max(8, total_cap // max(1, len(requested)))
        effects.append({
            "id": f"effect_{index:02d}_{_slug(name)}",
            "name": name,
            "max_particles": cap,
            "emission_rate_per_second": min(18, max(2, cap // 8)),
            "lifetime_seconds": [0.8, 2.4],
            "pooling": True,
            "pause_when_offscreen": True,
            "texture": "replace_with_licensed_local_asset",
            "blend_mode": "alpha",
        })
    return {"schema_version": 1, "profile": profile, "global_particle_cap": total_cap, "effects": effects, "rules": ["Use pool de partículas.", "Pause emissores fora da câmera.", "Não use transparência em tela inteira sem teste de desempenho.", "Revise licenças de texturas antes de publicar."]}


def _svg(layout: dict[str, Any], environment: str) -> str:
    palette = _PALETTES.get(environment, _PALETTES["generic"])
    grid = layout["grid"]
    cell = 18
    width = len(grid[0]) * cell
    height = len(grid) * cell
    chunks = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Prévia de mapa">', f'<rect width="{width}" height="{height}" fill="{palette["floor"]}"/>']
    for y, row in enumerate(grid):
        for x, tile in enumerate(row):
            color = palette.get(_TILE_COLORS.get(tile, "floor"), palette["floor"])
            if tile != "F":
                chunks.append(f'<rect x="{x * cell}" y="{y * cell}" width="{cell}" height="{cell}" fill="{color}"/>')
    chunks.append(f'<title>{html.escape(layout["game"])} — {html.escape(environment)}</title></svg>')
    return "".join(chunks)


def _environment_plan(args: dict[str, Any], layout: dict[str, Any], particles: dict[str, Any], engine: str) -> str:
    game = layout["game"]
    description = _clean(args.get("description") or args.get("premise") or "Ambiente explorável com objetivos claros e leitura visual consistente.", _MAX_TEXT)
    return (
        f"# Ambiente — {game}\n\n"
        f"- **Tipo:** {layout['environment_type']}\n- **Bioma:** {layout['biome']}\n- **Perspectiva:** {layout['perspective']}\n- **Engine alvo:** {engine}\n- **Mapa lógico:** {layout['dimensions']['tiles_x']} × {layout['dimensions']['tiles_y']} tiles\n\n"
        f"## Direção\n{description}\n\n"
        "## Espaço jogável\n"
        "- Entrada segura: apresente controle e objetivo sem combate imediato.\n"
        "- Exploração: ofereça caminhos legíveis, pontos de referência e retorno compreensível.\n"
        "- Desafio: use obstáculos, inimigos ou enigmas compatíveis com a mecânica principal.\n"
        "- Recompensa: posicione uma melhoria, atalho ou informação narrativa após o risco.\n"
        "- Saída: mantenha uma rota de retorno e checkpoint adequados ao tamanho do mapa.\n\n"
        "## Partículas e desempenho\n"
        f"- Perfil: **{particles['profile']}**; limite global inicial: **{particles['global_particle_cap']}**.\n"
        "- Cada emissor deve usar pool e ser pausado fora da câmera.\n"
        "- Comece com texturas pequenas licenciadas e teste transparências em PCs fracos.\n"
        "- O arquivo `particle_presets.json` descreve efeitos para configurar/importar manualmente na engine.\n\n"
        "> Este pacote cria arquivos locais de planejamento e configuração. Ele não instala engine, não executa código e não baixa assets.\n"
    )


def _engine_guide(engine: str) -> str:
    title = {"godot": "Godot", "unity": "Unity", "unreal": "Unreal Engine", "phaser": "Phaser", "babylon": "Babylon.js", "babylon.js": "Babylon.js", "blender": "Blender"}.get(engine, "engine escolhida")
    return (
        f"# Guia de importação — {title}\n\n"
        "1. Revise `level_layout.json` e adapte os tiles/volumes à escala do projeto.\n"
        "2. Importe ou crie apenas assets com licença compatível.\n"
        "3. Recrie cada entrada de `particle_presets.json` no sistema de partículas da engine.\n"
        "4. Ative pooling, pause emissores fora da câmera e respeite o limite global.\n"
        "5. Faça uma cena de teste antes de inserir o ambiente no jogo principal.\n\n"
        "> O Rafael não instala, executa ou altera projetos de engine automaticamente. A integração final é revisada por você.\n"
    )


def _manifest(args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    environment = _environment(args.get("environment_type") or args.get("environment") or args.get("scene_type"))
    engine = _engine(args.get("engine"))
    layout = _layout_data(args, environment)
    particles = _particle_data(args, environment)
    preview = _svg(layout, environment)
    manifest = {"game": layout["game"], "engine": engine, "environment_type": environment, "files": ["environment_plan.md", "level_layout.json", "particle_presets.json", "map_preview.svg", "engine_import_guide.md"], "local_only": True, "requires_confirmation_to_write": True}
    return manifest, layout, particles, preview


def game_environment_pack(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action") or "status", 40).lower()
    aliases = {"environment": "preview", "scene": "preview", "landscape": "preview", "labyrinth": "preview", "particles": "preview", "generate": "create", "export": "create"}
    action = aliases.get(action, action)
    if action == "status":
        return {"ok": True, "local_only": True, "actions": ["status", "preview", "create"], "environment_types": sorted(_ENVIRONMENTS), "engines": sorted(_ENGINES), "message": "Cria em prévia cenários, mapas lógicos, labirintos e partículas leves; gravar exige confirmed=true."}
    if action not in {"preview", "create"}:
        return {"ok": False, "message": "Ação inválida. Use status, preview ou create."}
    manifest, layout, particles, preview = _manifest(args)
    destination = _project_dir(args) / "assets" / "environment"
    if action == "preview":
        return {"ok": True, "preview_only": True, "output_dir": str(destination), "manifest": manifest, "layout_summary": {"dimensions": layout["dimensions"], "zones": layout["zones"], "legend": layout["legend"]}, "particle_summary": {"profile": particles["profile"], "global_particle_cap": particles["global_particle_cap"], "effects": [item["name"] for item in particles["effects"]]}, "map_preview_svg": preview[:3000], "message": "Prévia do ambiente pronta; nenhum arquivo foi gravado."}
    if not bool(args.get("confirmed", False)):
        return {"ok": False, "requires_confirmation": True, "message": "Criar o pacote de ambiente exige confirmed=true após revisar a prévia."}
    environment = manifest["environment_type"]
    engine = manifest["engine"]
    created = {
        "environment_plan.md": _environment_plan(args, layout, particles, engine),
        "level_layout.json": json.dumps(layout, ensure_ascii=False, indent=2),
        "particle_presets.json": json.dumps(particles, ensure_ascii=False, indent=2),
        "map_preview.svg": preview,
        "engine_import_guide.md": _engine_guide(engine),
        "environment_manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
    }
    for name, content in created.items():
        _write(destination / name, content)
    return {"ok": True, "created": True, "local_only": True, "environment_type": environment, "directory": str(destination), "files": sorted(created), "message": "Pacote de ambiente criado localmente. Revise o mapa e importe os perfis de partículas na engine escolhida."}


__all__ = ["game_environment_pack"]
