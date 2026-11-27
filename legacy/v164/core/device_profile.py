"""Adaptação ao aparelho: notebook ou desktop, bateria, tela e memória decidem o modo de energia e o tamanho da interface.

* ``detect`` tira uma foto curta do aparelho (CPU, RAM, bateria, tela). Nada fica rodando em laço.
* ``power_mode`` escolhe ``eco`` (notebook na bateria, bateria baixa, pouca RAM), ``normal`` ou ``turbo`` (desktop ou notebook na tomada, com
  folga de hardware). O usuário pode fixar um modo (``theme.update({"power_mode": "eco"})`` ou "modo economia").
* ``tuning`` traduz o modo e o tamanho da tela em números: de quanto em quanto tempo a ilha consulta a música, a velocidade da HUD,
  o intervalo dos vigias (reunião, gatilhos), se os trabalhadores de fundo ficam desligados e a escala sugerida da ilha.
* ``PowerWatcher`` revê o modo de tempos em tempos (tirou da tomada, bateria baixa) e avisa quando muda.

Só leitura: não mexe em clocks, plano de energia nem processos.
"""
from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from typing import Any, Callable

LOW_BATTERY = 25.0
LOW_RAM_GB = 6.0
SCREEN_SMALL = (1366, 768)
SCREEN_LARGE = (2200, 1200)


def detect(screen: tuple[int, int, float] | None = None, psutil_module: Any = None) -> dict[str, Any]:
    """Foto do aparelho. ``screen`` = (largura, altura, escala do Windows) se a interface já souber; ``psutil_module`` é para teste."""
    info: dict[str, Any] = {"platform": platform.system().lower() or "unknown", "cpus": max(1, int(os.cpu_count() or 1)), "ram_gb": 0.0,
                            "memory_percent": 0.0, "battery": None, "ac_power": None,
                            "screen": {"width": int(screen[0]), "height": int(screen[1]), "scale": float(screen[2])} if screen else None}
    try:
        psutil = psutil_module
        if psutil is None:
            import psutil  # type: ignore[no-redef]
        info["cpus"] = max(1, int(psutil.cpu_count(logical=True) or info["cpus"]))
        memory = psutil.virtual_memory()
        info["ram_gb"] = round(float(memory.total) / 1024 ** 3, 1)
        info["memory_percent"] = round(float(memory.percent), 1)
        battery = psutil.sensors_battery()
        if battery is not None:
            info["battery"] = round(float(battery.percent), 0)
            info["ac_power"] = bool(battery.power_plugged)
    except Exception:  # noqa: BLE001 - sem psutil ou sem sensor: segue com o que tem
        pass
    return info


def kind(info: dict[str, Any]) -> str:
    """``notebook`` se há bateria; senão ``desktop``."""
    return "notebook" if info.get("battery") is not None else "desktop"


def screen_class(info: dict[str, Any]) -> str:
    screen = info.get("screen")
    if not screen:
        return "media"
    pixels = int(screen["width"]) * int(screen["height"])
    if pixels <= SCREEN_SMALL[0] * SCREEN_SMALL[1]:
        return "pequena"
    return "grande" if pixels >= SCREEN_LARGE[0] * SCREEN_LARGE[1] else "media"


def power_mode(info: dict[str, Any], override: str = "auto") -> str:
    """eco | normal | turbo. ``override`` diferente de ``auto`` vence."""
    if override in {"eco", "normal", "turbo"}:
        return override
    on_battery = info.get("battery") is not None and info.get("ac_power") is False
    low_battery = info.get("battery") is not None and float(info["battery"]) <= LOW_BATTERY and info.get("ac_power") is not True
    weak = (0 < float(info.get("ram_gb") or 0) < LOW_RAM_GB) or int(info.get("cpus") or 1) <= 2 or float(info.get("memory_percent") or 0) >= 88
    if on_battery or low_battery or weak:
        return "eco"
    strong = int(info.get("cpus") or 1) >= 8 and float(info.get("ram_gb") or 0) >= 12
    return "turbo" if strong else "normal"


@dataclass(frozen=True)
class Tuning:
    mode: str
    media_poll_ms: int  # de quanto em quanto tempo a ilha pergunta ao Windows o que toca
    goals_refresh_s: int  # atualização da aba Andamento quando fechada
    animation_interval_ms: int  # HUD e animações
    metric_interval_ms: int  # CPU/RAM na HUD
    watcher_interval_s: float  # vigias de reunião e de gatilhos de arquivo
    background_workers: bool  # trabalhadores opcionais de fundo
    island_scale: float  # escala sugerida da ilha para o tamanho da tela


def tuning(mode: str, info: dict[str, Any] | None = None) -> Tuning:
    table = {"eco": (12000, 30, 400, 40000, 45.0, False), "normal": (4000, 9, 240, 15000, 15.0, True), "turbo": (3000, 6, 160, 8000, 10.0, True)}
    mode = mode if mode in table else "normal"
    media, goals, anim, metric, watcher, workers = table[mode]
    size = screen_class(info or {})
    scale = {"pequena": 0.9, "media": 1.0, "grande": 1.2}[size]
    if info and info.get("screen") and float(info["screen"].get("scale") or 1.0) >= 1.5:
        scale = max(scale, 1.1)  # tela com escala alta do Windows: ilha um pouco maior para ler
    return Tuning(mode, media, goals, anim, metric, watcher, workers, scale)


def describe(info: dict[str, Any], mode: str, override: str = "auto") -> str:
    """Frase curta para falar ou mostrar."""
    parts = [("Notebook" if kind(info) == "notebook" else "Desktop")]
    if info.get("battery") is not None:
        parts.append(f"bateria {int(info['battery'])}% ({'na tomada' if info.get('ac_power') else 'na bateria'})")
    screen = info.get("screen")
    if screen:
        parts.append(f"tela {screen['width']}x{screen['height']}")
    parts.append(f"{info.get('cpus', '?')} núcleos, {info.get('ram_gb', '?')} GB de RAM")
    names = {"eco": "economia", "normal": "normal", "turbo": "desempenho"}
    how = "fixado por você" if override != "auto" else "automático"
    return ", ".join(parts) + f". Modo de energia: {names.get(mode, mode)} ({how})."


class PowerWatcher:
    """Revê o modo de energia; ``step()`` devolve o modo novo quando mudou (tomada, bateria baixa) e ``None`` quando não."""

    def __init__(self, read: Callable[[], dict[str, Any]], override: Callable[[], str] = lambda: "auto"):
        self._read, self._override = read, override
        self.mode: str | None = None

    def step(self) -> str | None:
        mode = power_mode(self._read(), self._override())
        if mode != self.mode:
            self.mode = mode
            return mode
        return None
