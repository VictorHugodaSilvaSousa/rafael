"""Personalização: tema (presets, cor de destaque), posição, tamanho e transparência da ilha, e modo de energia.

Tudo mora em ``memory/personalizacao.json`` (só no seu PC, fora do git) e só é alterado por VOCÊ: pela página Ajustes da interface ou
por frases digitadas ("tema roxo", "ilha embaixo", "ilha maior", "transparência 80%", "modo economia"). O modelo de IA não tem ferramenta
para isso. Este módulo não usa Qt: ele só valida, guarda e entrega valores; quem desenha é ``ui_island`` / ``ui_shell`` / ``ui``.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
PREFS_PATH = BASE_DIR / "memory" / "personalizacao.json"
_lock = threading.Lock()

# bg/card/line = fundos e bordas; text/dim = textos; accent = cor de destaque; on_accent = texto sobre o destaque
PRESETS: dict[str, dict[str, str]] = {
    "lima": {"bg": "#0b0d0c", "card": "#1a1e1c", "line": "#2a302d", "text": "#f2f5f2", "dim": "#8a948d", "accent": "#c6f432", "on_accent": "#0b0d0c"},
    "ciano": {"bg": "#00080d", "card": "#04141c", "line": "#0d3347", "text": "#d8f8ff", "dim": "#5ab8cc", "accent": "#00d4ff", "on_accent": "#00080d"},
    "roxo": {"bg": "#0c0a12", "card": "#1a1626", "line": "#2e2745", "text": "#f1edfa", "dim": "#9a90b8", "accent": "#a78bfa", "on_accent": "#0c0a12"},
    "rosa": {"bg": "#120a0e", "card": "#241520", "line": "#3d2434", "text": "#faeef3", "dim": "#b890a2", "accent": "#f472b6", "on_accent": "#120a0e"},
    "laranja": {"bg": "#0f0b08", "card": "#211810", "line": "#3a2a1c", "text": "#faf1e8", "dim": "#b39a85", "accent": "#fb923c", "on_accent": "#0f0b08"},
    "claro": {"bg": "#f4f5f2", "card": "#e6e9e3", "line": "#cdd3c8", "text": "#16190f", "dim": "#5d6657", "accent": "#3f7d20", "on_accent": "#ffffff"},
    "contraste": {"bg": "#000000", "card": "#111111", "line": "#ffffff", "text": "#ffffff", "dim": "#d0d0d0", "accent": "#ffe600", "on_accent": "#000000"},
}
PRESET_NAMES = {"lima": "Lima (padrão)", "ciano": "Ciano HUD", "roxo": "Roxo", "rosa": "Rosa", "laranja": "Laranja", "claro": "Claro",
                "contraste": "Alto contraste"}
COLOR_WORDS = {"verde": "#4ade80", "lima": "#c6f432", "azul": "#38bdf8", "ciano": "#00d4ff", "roxo": "#a78bfa", "violeta": "#8b5cf6",
               "rosa": "#f472b6", "laranja": "#fb923c", "vermelho": "#f87171", "amarelo": "#facc15", "branco": "#f5f5f5", "dourado": "#e6b422"}
POSITIONS = ("top-center", "top-left", "top-right", "bottom-center", "bottom-left", "bottom-right")
POSITION_NAMES = {"top-center": "Topo, centro", "top-left": "Topo, esquerda", "top-right": "Topo, direita", "bottom-center": "Embaixo, centro",
                  "bottom-left": "Embaixo, esquerda", "bottom-right": "Embaixo, direita"}
POWER_MODES = ("auto", "eco", "normal", "turbo")
POWER_NAMES = {"auto": "Automático", "eco": "Economia", "normal": "Normal", "turbo": "Desempenho"}
SCALE_RANGE = (0.8, 1.5)
OPACITY_RANGE = (0.5, 1.0)
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULTS: dict[str, Any] = {
    "preset": "lima", "accent": "",
    "island": {"position": "top-center", "scale": 1.0, "opacity": 1.0},
    "power_mode": "auto",
}


def _clamp(value: Any, low: float, high: float, default: float) -> float:
    try:
        return round(min(high, max(low, float(value))), 2)
    except (TypeError, ValueError):
        return default


def validate(raw: Any) -> dict[str, Any]:
    """Devolve sempre um ajuste válido: valor estranho vira o padrão, números ficam dentro dos limites."""
    data = raw if isinstance(raw, dict) else {}
    island = data.get("island") if isinstance(data.get("island"), dict) else {}
    accent = str(data.get("accent") or "").strip()
    preset = str(data.get("preset") or "lima")
    position = str(island.get("position") or "top-center")
    power = str(data.get("power_mode") or "auto")
    return {
        "preset": preset if preset in PRESETS else "lima",
        "accent": accent.lower() if HEX.match(accent) else "",
        "island": {"position": position if position in POSITIONS else "top-center",
                   "scale": _clamp(island.get("scale", 1.0), *SCALE_RANGE, 1.0),
                   "opacity": _clamp(island.get("opacity", 1.0), *OPACITY_RANGE, 1.0)},
        "power_mode": power if power in POWER_MODES else "auto",
    }


def load(path: Path | None = None) -> dict[str, Any]:
    try:
        raw = json.loads(Path(path or PREFS_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    return validate(raw)


def save(prefs: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    clean = validate(prefs)
    target = Path(path or PREFS_PATH)
    with _lock:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(target)
    return clean


def update(changes: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    """Aplica mudanças parciais (``{"preset": "roxo"}``, ``{"island": {"scale": 1.2}}``) sobre o que está salvo."""
    current = load(path)
    for key, value in changes.items():
        if key == "island" and isinstance(value, dict):
            current["island"] = {**current["island"], **value}
        else:
            current[key] = value
    return save(current, path)


def reset(path: Path | None = None) -> dict[str, Any]:
    return save(DEFAULTS, path)


def palette(prefs: dict[str, Any] | None = None) -> dict[str, str]:
    """Cores finais: o preset, com a cor de destaque trocada se o usuário escolheu uma."""
    prefs = validate(prefs if prefs is not None else load())
    colors = dict(PRESETS[prefs["preset"]])
    if prefs["accent"]:
        colors["accent"] = prefs["accent"]
        colors["on_accent"] = on_color(prefs["accent"])
    return colors


def mix(first: str, second: str, amount: float) -> str:
    """Mistura duas cores #rrggbb (amount 0 = primeira, 1 = segunda). Cor inválida devolve a primeira."""
    if not (HEX.match(first or "") and HEX.match(second or "")):
        return first
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (first, second))
    return "#" + "".join(f"{round(x + (y - x) * max(0.0, min(1.0, amount))):02x}" for x, y in zip(a, b))


def on_color(background: str) -> str:
    """Texto preto ou branco, o que ler melhor sobre a cor dada (luminância)."""
    if not HEX.match(background or ""):
        return "#000000"
    r, g, b = (int(background[i:i + 2], 16) for i in (1, 3, 5))
    return "#0b0d0c" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def island_origin(position: str, screen: tuple[int, int, int, int], size: tuple[int, int], margin: int = 8) -> tuple[int, int]:
    """Canto superior esquerdo da ilha para a posição escolhida. ``screen`` = (x, y, largura, altura) da área útil."""
    sx, sy, sw, sh = screen
    w, h = size
    column = position.split("-")[1] if "-" in position else "center"
    x = {"left": sx + margin, "right": sx + sw - w - margin}.get(column, sx + (sw - w) // 2)
    y = sy + margin if position.startswith("top") else sy + sh - h - margin
    return max(sx, x), max(sy, y)


# ----------------------------------------------------------------------------------------------- frases digitadas
def _plain(text: str) -> str:
    base = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(base.split())


def parse_command(text: str) -> tuple[str, Any] | None:
    """('preset', nome) | ('accent', '#rrggbb') | ('position', pos) | ('scale', f) | ('scale_step', ±) | ('opacity', f) | ('power', modo) |
    ('reset', None) | ('status', None) | None. Só frases da pessoa."""
    raw = str(text or "").strip()
    if len(raw) > 120:
        return None
    word = _plain(raw)
    if re.search(r"\b(restaur\w*|resetar|voltar ao padrao)\b.*\b(tema|aparencia|visual|ilha)\b|\b(tema|aparencia)\b.*\bpadrao\b", word):
        return ("reset", None)
    match = re.match(r"^(?:rafael )?(?:mud\w+ )?(?:o )?tema(?: para| pra| de| do)?(?: (?:o )?)?(\w+)$", word)
    if match and match.group(1) in (set(PRESETS) | {"escuro", "padrao", "hud"}):
        return ("preset", {"escuro": "lima", "padrao": "lima", "hud": "ciano"}.get(match.group(1), match.group(1)))
    match = re.search(r"\b(?:cor|destaque)\b.{0,15}?(#[0-9a-f]{6})\b", word)
    if match:
        return ("accent", match.group(1))
    match = re.search(r"\bcor (?:da ilha |de destaque |do destaque )?(?:para |pra |em )?(\w+)$", word)
    if match and match.group(1) in COLOR_WORDS:
        return ("accent", COLOR_WORDS[match.group(1)])
    if re.search(r"\bilha\b", word):
        corner = "top" if re.search(r"\b(em cima|no topo|topo|acima)\b", word) else "bottom" if re.search(r"\b(embaixo|em baixo|no fundo|abaixo)\b", word) else ""
        side = "left" if re.search(r"\besquerd\w*", word) else "right" if re.search(r"\bdireit\w*", word) else "center" if re.search(r"\b(centro|meio)\b", word) else ""
        if corner or side:
            return ("position", f"{corner or 'top'}-{side or 'center'}")
        if re.search(r"\b(maior|aumentar|crescer)\b", word):
            return ("scale_step", 0.1)
        if re.search(r"\b(menor|diminuir|reduzir)\b", word):
            return ("scale_step", -0.1)
        match = re.search(r"\b(?:tamanho|escala)\b\D{0,10}(\d{2,3})\s*%?", word)
        if match:
            return ("scale", int(match.group(1)) / 100)
    match = re.search(r"\b(?:transparencia|opacidade)\b\D{0,10}(\d{2,3})\s*%?", word)
    if match:
        return ("opacity", int(match.group(1)) / 100)
    match = re.search(r"\bmodo (?:de )?(economia|eco|normal|desempenho|turbo|automatico|auto)\b", word)
    if match:
        return ("power", {"economia": "eco", "eco": "eco", "normal": "normal", "desempenho": "turbo", "turbo": "turbo",
                          "automatico": "auto", "auto": "auto"}[match.group(1)])
    if re.search(r"\b(como esta o pc|perfil do dispositivo|status do dispositivo|meu notebook ou desktop)\b", word):
        return ("status", None)
    return None


def apply_command(kind: str, value: Any, path: Path | None = None) -> dict[str, Any]:
    """Executa um comando já interpretado e devolve os ajustes novos."""
    if kind == "reset":
        return reset(path)
    if kind == "preset":
        return update({"preset": value, "accent": ""}, path)  # trocar o tema limpa a cor personalizada
    if kind == "accent":
        return update({"accent": value}, path)
    if kind == "position":
        return update({"island": {"position": value}}, path)
    if kind == "scale":
        return update({"island": {"scale": value}}, path)
    if kind == "scale_step":
        return update({"island": {"scale": load(path)["island"]["scale"] + float(value)}}, path)
    if kind == "opacity":
        return update({"island": {"opacity": value}}, path)
    if kind == "power":
        return update({"power_mode": value}, path)
    return load(path)
