"""Assets 2D locais, determinísticos e leves para protótipos de jogos.

Este módulo não tenta se passar por geração de arte por IA. Ele entrega assets
utilizáveis: folhas de sprites com transparência, fundos de cenário em camadas e
atlas de partículas, todos criados sob demanda e sem rede.
"""
from __future__ import annotations

import hashlib
import math
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

_IMAGE_FORMATS = {".png": "PNG", ".webp": "WEBP"}
_MAX_PIXELS = 4_000_000
_KINDS = {"character", "npc", "weapon", "item", "environment", "particle", "key_art"}


def _number(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(maximum, int(value)))
    except (TypeError, ValueError):
        return default


def _seed(prompt: str) -> int:
    return int.from_bytes(hashlib.sha256(prompt.encode("utf-8", "replace")).digest()[:8], "big")


def _palette(prompt: str) -> dict[str, tuple[int, int, int, int]]:
    source = hashlib.sha256(prompt.encode("utf-8", "replace")).digest()
    def color(offset: int, floor: int = 35) -> tuple[int, int, int, int]:
        return tuple(floor + source[(offset + part) % len(source)] % (220 - floor) for part in range(3)) + (255,)
    return {"hair": color(0, 25), "skin": color(3, 105), "cloth": color(6, 35), "trim": color(9, 95), "magic": color(12, 120), "shadow": (12, 18, 33, 225)}


def _save(image: Image.Image, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format=_IMAGE_FORMATS[destination.suffix.lower()], lossless=True)


def _character_sheet(prompt: str, width: int, height: int) -> tuple[Image.Image, dict[str, Any]]:
    cell = max(64, min(192, width // 4, height // 4))
    sheet = Image.new("RGBA", (cell * 4, cell * 4), (0, 0, 0, 0))
    palette = _palette(prompt)
    frames: list[dict[str, Any]] = []
    for index in range(16):
        column, row = index % 4, index // 4
        x0, y0 = column * cell, row * cell
        draw = ImageDraw.Draw(sheet, "RGBA")
        bob = int(math.sin((index % 4) / 3 * math.tau) * cell * 0.035)
        facing = -1 if row == 1 else 1
        cx = x0 + cell // 2 + (index % 4 - 1) * cell // 24
        floor = y0 + int(cell * 0.84)
        shadow_w = int(cell * 0.26)
        draw.ellipse((cx - shadow_w, floor - cell // 20, cx + shadow_w, floor + cell // 18), fill=(0, 0, 0, 72))
        head_r = int(cell * 0.12)
        head_y = y0 + int(cell * 0.28) + bob
        draw.ellipse((cx - head_r - 2, head_y - head_r - 2, cx + head_r + 2, head_y + head_r + 2), fill=palette["shadow"])
        draw.ellipse((cx - head_r, head_y - head_r, cx + head_r, head_y + head_r), fill=palette["skin"])
        draw.pieslice((cx - head_r, head_y - head_r - 2, cx + head_r, head_y + head_r // 2), 180, 360, fill=palette["hair"])
        body_top = head_y + head_r - 1
        body_bottom = floor - int(cell * 0.13)
        body_w = int(cell * 0.17)
        cloak = [(cx - body_w - 4, body_top + 4), (cx + body_w + 4, body_top + 4), (cx + body_w + 7, body_bottom), (cx - body_w - 7, body_bottom)]
        draw.polygon(cloak, fill=palette["cloth"], outline=palette["shadow"])
        draw.line((cx, body_top + 6, cx, body_bottom - 2), fill=palette["trim"], width=max(2, cell // 24))
        arm_y = body_top + int(cell * 0.20)
        arm_shift = int(math.sin((index % 4) / 3 * math.tau) * cell * 0.12)
        draw.line((cx - body_w, arm_y, cx - body_w - facing * int(cell * 0.16), arm_y + arm_shift), fill=palette["shadow"], width=max(4, cell // 13))
        draw.line((cx - body_w, arm_y, cx - body_w - facing * int(cell * 0.16), arm_y + arm_shift), fill=palette["skin"], width=max(2, cell // 20))
        leg_gap = max(3, cell // 18)
        step = int(math.sin((index % 4) / 3 * math.tau) * cell * 0.10)
        for side, offset in ((-1, step), (1, -step)):
            lx = cx + side * leg_gap
            draw.line((lx, body_bottom - cell // 12, lx + side * cell // 28, floor + offset // 3), fill=palette["shadow"], width=max(4, cell // 12))
        label = ("idle", "walk", "action", "recover")[row]
        frames.append({"index": index, "state": label, "column": column, "row": row, "x": x0, "y": y0, "width": cell, "height": cell, "duration_ms": 130 if label == "walk" else 170})
    metadata = {"asset_kind": "character", "transparent": True, "sprite_sheet": {"columns": 4, "rows": 4, "frame_width": cell, "frame_height": cell, "frames": frames}, "animations": {"idle": [0, 1, 2, 3], "walk": [4, 5, 6, 7], "action": [8, 9, 10, 11], "recover": [12, 13, 14, 15]}}
    return sheet, metadata


def _environment(prompt: str, width: int, height: int, with_hero: bool) -> tuple[Image.Image, dict[str, Any]]:
    seed = _seed(prompt)
    rng = random.Random(seed)
    top = (24 + seed % 40, 56 + (seed >> 8) % 45, 106 + (seed >> 16) % 55)
    bottom = (110 + (seed >> 24) % 70, 56 + (seed >> 32) % 46, 130 + (seed >> 40) % 70)
    image = Image.new("RGBA", (width, height), top + (255,))
    draw = ImageDraw.Draw(image, "RGBA")
    for y in range(height):
        ratio = y / max(1, height - 1)
        rgb = tuple(int(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(3))
        draw.line((0, y, width, y), fill=rgb + (255,))
    horizon = int(height * 0.58)
    draw.ellipse((int(width * .62), int(height * .08), int(width * .91), int(height * .40)), fill=(255, 210, 144, 95))
    for layer, alpha in ((0.35, 90), (0.47, 130), (0.62, 210)):
        points = [(0, horizon)]
        for x in range(0, width + 1, max(20, width // 14)):
            points.append((x, int(height * layer + rng.randint(-height // 14, height // 14))))
        points.extend([(width, horizon), (0, horizon)])
        draw.polygon(points, fill=(14, 24, 50, alpha))
    draw.rectangle((0, horizon, width, height), fill=(15, 42, 38, 255))
    for x in range(0, width + 1, max(36, width // 20)):
        tree_h = rng.randint(max(32, height // 9), max(48, height // 4))
        trunk = max(3, width // 200)
        draw.rectangle((x - trunk, horizon - tree_h // 3, x + trunk, horizon), fill=(38, 27, 34, 255))
        draw.polygon([(x, horizon - tree_h), (x - tree_h // 4, horizon - tree_h // 4), (x + tree_h // 4, horizon - tree_h // 4)], fill=(25, 67, 64, 255))
    if with_hero:
        hero, _ = _character_sheet(prompt, min(480, width), min(480, height))
        cell = hero.width // 4
        frame = hero.crop((0, 0, cell, cell)).resize((int(height * .44), int(height * .44)), Image.Resampling.NEAREST)
        image.alpha_composite(frame, (int(width * .43), horizon - int(height * .40)))
    return image, {"asset_kind": "key_art" if with_hero else "environment", "transparent": False, "layers": ["sky", "sun", "mountains", "ground", "foreground"]}


def _particle_atlas(prompt: str, width: int, height: int) -> tuple[Image.Image, dict[str, Any]]:
    cell = max(48, min(128, width // 4, height // 4))
    atlas = Image.new("RGBA", (cell * 4, cell * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(atlas, "RGBA")
    palette = _palette(prompt)
    rng = random.Random(_seed(prompt))
    frames: list[dict[str, Any]] = []
    for index in range(16):
        column, row = index % 4, index // 4
        x0, y0 = column * cell, row * cell
        progress = index / 15
        cx, cy = x0 + cell // 2, y0 + cell // 2
        radius = max(3, int(cell * (0.08 + progress * 0.20)))
        glow = palette["magic"][:3]
        draw.ellipse((cx - radius * 2, cy - radius * 2, cx + radius * 2, cy + radius * 2), fill=glow + (max(10, int(65 * (1 - progress))),))
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=glow + (max(30, int(230 * (1 - progress))),))
        for spark in range(9):
            angle = (math.tau * spark / 9) + progress * 2.4
            distance = cell * (0.10 + progress * .36) * (0.6 + rng.random() * .65)
            sx, sy = cx + int(math.cos(angle) * distance), cy + int(math.sin(angle) * distance)
            spark_r = max(1, int(cell * .025 * (1 - progress)))
            draw.ellipse((sx - spark_r, sy - spark_r, sx + spark_r, sy + spark_r), fill=(255, 245, 205, max(20, int(240 * (1 - progress)))))
        frames.append({"index": index, "x": x0, "y": y0, "width": cell, "height": cell, "duration_ms": 55})
    return atlas, {"asset_kind": "particle", "transparent": True, "atlas": {"columns": 4, "rows": 4, "frame_width": cell, "frame_height": cell, "frames": frames}, "recommended": {"fps": 18, "loop": True, "blend_mode": "add", "max_instances_lite": 48}}


def _prop_atlas(prompt: str, width: int, height: int, kind: str) -> tuple[Image.Image, dict[str, Any]]:
    """Cria atlas transparente para armas ou itens sem incluir texto no sprite."""
    cell = max(48, min(128, width // 4, height // 4))
    atlas = Image.new("RGBA", (cell * 4, cell * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(atlas, "RGBA")
    palette = _palette(prompt)
    for index in range(16):
        column, row = index % 4, index // 4
        x0, y0 = column * cell, row * cell
        cx, cy = x0 + cell // 2, y0 + cell // 2
        tilt = (index % 4 - 1.5) * cell * 0.035
        if kind == "weapon":
            blade = [(cx - cell * .07, cy + cell * .27), (cx + cell * .05, cy + cell * .27), (cx + cell * .11 + tilt, cy - cell * .25), (cx - cell * .02 + tilt, cy - cell * .19)]
            draw.polygon(blade, fill=(225, 236, 250, 255), outline=palette["shadow"])
            draw.rectangle((int(cx - cell * .11), int(cy + cell * .12), int(cx + cell * .11), int(cy + cell * .18)), fill=palette["trim"], outline=palette["shadow"])
            draw.line((cx - cell * .01, cy + cell * .18, cx - cell * .12, cy + cell * .35), fill=palette["cloth"], width=max(3, cell // 15))
        else:
            radius = int(cell * (.17 + (index % 3) * .015))
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=palette["magic"], outline=palette["shadow"], width=max(2, cell // 30))
            draw.rectangle((int(cx - cell * .07), int(cy - cell * .30), int(cx + cell * .07), int(cy - cell * .15)), fill=palette["trim"], outline=palette["shadow"])
            draw.ellipse((int(cx - cell * .03), int(cy - cell * .26), int(cx + cell * .03), int(cy - cell * .20)), fill=(255, 245, 205, 230))
    return atlas, {"asset_kind": kind, "transparent": True, "atlas": {"columns": 4, "rows": 4, "frame_width": cell, "frame_height": cell}, "recommended": {"usage": "sprite ou inventário", "max_instances_lite": 24}}


def create_game_asset(prompt: str, output_path: str, kind: str = "key_art", width: int = 960, height: int = 540, overwrite: bool = False, confirmed: bool = False) -> dict[str, Any]:
    """Cria um asset de jogo local e importável; gravar exige confirmação explícita."""
    clean_prompt = " ".join(str(prompt or "").replace("\x00", "").split())[:800]
    kind = str(kind or "key_art").strip().lower()
    if kind not in _KINDS:
        return {"ok": False, "message": f"Tipo de asset inválido: {kind}."}
    destination = Path(output_path).expanduser()
    if destination.suffix.lower() not in _IMAGE_FORMATS:
        return {"ok": False, "message": "Assets de jogo usam .png ou .webp para preservar transparência quando necessária."}
    if destination.exists() and not overwrite:
        return {"ok": False, "message": f"O asset já existe: {destination}"}
    if destination.exists() and overwrite and not confirmed:
        return {"ok": False, "message": "Sobrescrever um asset exige confirmed=true."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Criar um asset exige confirmed=true."}
    width = _number(width, 960, 320, 1920)
    height = _number(height, 540, 240, 1080)
    if width * height > _MAX_PIXELS:
        height = max(240, _MAX_PIXELS // width)
    try:
        if kind in {"character", "npc"}:
            image, metadata = _character_sheet(clean_prompt, width, height)
            metadata["asset_kind"] = kind
        elif kind in {"weapon", "item"}:
            image, metadata = _prop_atlas(clean_prompt, width, height, kind)
        elif kind == "particle":
            image, metadata = _particle_atlas(clean_prompt, width, height)
        else:
            image, metadata = _environment(clean_prompt, width, height, with_hero=kind == "key_art")
        _save(image, destination)
        return {"ok": True, "output": str(destination), "mode": "local_game_asset", "width": image.width, "height": image.height, **metadata, "message": "Asset local criado para importação; nenhum prompt ou arquivo foi enviado à rede."}
    except Exception as exc:
        return {"ok": False, "message": f"Falha ao criar asset de jogo: {exc}"}


__all__ = ["create_game_asset"]
