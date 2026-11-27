"""Escolha de dispositivos de áudio que convive bem com headset (principalmente Bluetooth).

Abrir a entrada "Hands-Free" (HFP) de um headset Bluetooth faz o Windows trocar o fone para o perfil de
chamada (8 kHz mono): a música e o vídeo que a pessoa ouve ficam abafados. O WDM-KS pede o aparelho em
modo exclusivo e derruba o áudio dos outros programas. Por isso, sem escolha explícita da pessoa, o Rafael:

* nunca abre aparelhos "Hands-Free" nem WDM-KS por conta própria;
* por padrão usa SEMPRE a entrada/saída padrão do Windows (a escolha da pessoa); com ``avoid_hands_free``
  ligado no config, só procura outra (MME, WASAPI, DirectSound,
  nessa ordem) quando a padrão é "Hands-Free" ou WDM-KS.

``microphone_device`` e ``speaker_device`` no config.json continuam mandando: se estiverem preenchidos,
o Rafael usa exatamente o que a pessoa escolheu.
"""
from __future__ import annotations

import json
from typing import Any

HFP_MARKERS = ("hands-free", "handsfree", "bthhfenum", "hfp ag")
AVOID_HOSTAPIS = ("wdm-ks",)
HOSTAPI_ORDER = ("mme", "windows wasapi", "windows directsound")
VIRTUAL_NAMES = ("sound mapper", "driver de som", "driver de captura", "primary sound")


def is_hands_free(name: str) -> bool:
    low = str(name or "").lower()
    return any(marker in low for marker in HFP_MARKERS)


def _channels(device: dict[str, Any], kind: str) -> int:
    key = "max_input_channels" if kind == "input" else "max_output_channels"
    return int(device.get(key, 0) or 0)


def _usable_default(device: dict[str, Any], kind: str) -> bool:
    return (not is_hands_free(str(device.get("name", "")))
            and str(device.get("hostapi_name", "")).lower() not in AVOID_HOSTAPIS
            and _channels(device, kind) > 0)


def _usable_alternative(device: dict[str, Any], kind: str) -> bool:
    low = str(device.get("name", "")).lower()
    return _usable_default(device, kind) and not any(v in low for v in VIRTUAL_NAMES)


def choose_device(devices: list[dict[str, Any]], kind: str, configured: Any = None,
                  default_index: int | None = None, avoid_hands_free: bool = False) -> tuple[Any, str]:
    """Devolve (dispositivo, motivo). dispositivo None = padrão do PortAudio. ``kind``: input|output.

    Só troca o padrão do Windows se ``avoid_hands_free`` estiver ligado: a escolha da pessoa vale mais
    (o microfone do headset Bluetooth costuma ser justamente o Hands-Free).
    """
    if isinstance(configured, str) and configured.strip() and not configured.strip().lstrip("-").isdigit():
        # nome (ou parte do nome): os números dos aparelhos mudam quando o fone liga e desliga
        wanted = configured.strip().lower()
        for api in HOSTAPI_ORDER:
            for index, dev in enumerate(devices):
                if (str(dev.get("hostapi_name", "")).lower() == api and wanted in str(dev.get("name", "")).lower()
                        and _channels(dev, kind) > 0):
                    return index, f"{dev.get('name')}: escolhido na configuração"
        return None, f"'{configured.strip()}' não está conectado: usando o padrão do Windows"
    if configured not in (None, "", -1):
        return configured, "escolhido na configuração"
    if not avoid_hands_free:
        return None, "padrão do Windows"
    if default_index is not None and 0 <= default_index < len(devices) and _usable_default(devices[default_index], kind):
        return None, "padrão do Windows"
    for api in HOSTAPI_ORDER:
        for index, dev in enumerate(devices):
            if str(dev.get("hostapi_name", "")).lower() == api and _usable_alternative(dev, kind):
                return index, f"{dev.get('name')}: a padrão era Hands-Free ou exclusiva"
    return None, "padrão do Windows (sem alternativa segura)"


def inventory() -> tuple[list[dict[str, Any]], int | None, int | None]:
    """Lista do PortAudio com o nome do host API, mais os índices padrão de entrada e saída."""
    import sounddevice as sd

    hostapis = sd.query_hostapis()
    devices = []
    for dev in sd.query_devices():
        item = dict(dev)
        item["hostapi_name"] = hostapis[dev["hostapi"]]["name"]
        devices.append(item)
    default_in, default_out = sd.default.device
    return devices, (default_in if default_in >= 0 else None), (default_out if default_out >= 0 else None)


def configured_name(kind: str = "input") -> str:
    """Nome (ou parte) do aparelho escolhido no config.json, vazio se não houver."""
    from pathlib import Path

    try:
        data = json.loads((Path(__file__).resolve().parents[1] / "config" / "api_keys.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    raw = data.get("microphone_device" if kind == "input" else "speaker_device") if isinstance(data, dict) else ""
    raw = str(raw or "").strip()
    return "" if raw.lstrip("-").isdigit() else raw


def pick(kind: str, configured: Any = None, avoid_hands_free: bool = False) -> tuple[Any, str]:
    try:
        devices, default_in, default_out = inventory()
    except (OSError, ValueError, RuntimeError, ImportError):
        return (configured if configured not in ("", -1) else None), "sem inventário de áudio"
    return choose_device(devices, kind, configured, default_in if kind == "input" else default_out, avoid_hands_free)


def avoid_hands_free() -> bool:
    """Opção avoid_hands_free do config.json (desligada por padrão)."""
    import json
    from pathlib import Path

    try:
        data = json.loads((Path(__file__).resolve().parents[1] / "config" / "api_keys.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(isinstance(data, dict) and data.get("avoid_hands_free", False))


# ---------------------------------------------------------------- headset Bluetooth que o usuario esta usando
class MicDead(RuntimeError):
    """O microfone abriu mas só entrega silêncio digital (Bluetooth sem o perfil Hands-Free ativo)."""


_STOP_WORDS = {"stereo", "hands-free", "hands", "free", "ag", "audio", "headset", "fones", "de", "ouvido"}


def headset_id(name: str) -> str:
    """Identidade do aparelho: "Fones de ouvido (2- LU-995 Stereo)" e "Headset (LU-995 Hands-Free AG Audio)" -> "lu-995"."""
    import re

    match = re.search(r"\(([^)]*)\)", str(name or ""))
    if not match:
        return ""
    inner = re.sub(r"^\s*\d+\s*-\s*", "", match.group(1))
    words = [w for w in inner.split() if w.lower() not in _STOP_WORDS]
    return " ".join(words).lower()


def wants_headset(configured: Any) -> bool:
    return isinstance(configured, str) and configured.strip().lower() in {"headset", "auto", "fone", "fones"}


def pick_headset_mic(devices: list[dict[str, Any]], default_output: int | None, dead_count: int = 0) -> tuple[Any, str, int | None]:
    """(entrada, motivo, saída_hands-free_para_acordar). Segue o headset que está tocando agora.

    * entrada Hands-Free (MME) do MESMO aparelho dos fones padrão do Windows vem primeiro; sem par, a primeira;
    * dead_count 1: mesmo aparelho, mas devolve a saída Hands-Free para ser aberta em silêncio (acorda o HFP);
    * dead_count 2 ou mais, ou nenhum headset: usa o padrão do Windows.
    """
    if dead_count >= 2:
        return None, "headset mudo: usando o padrão do Windows", None
    mme = [(i, d) for i, d in enumerate(devices) if str(d.get("hostapi_name", "")).lower() == "mme"]
    inputs = [(i, d) for i, d in mme if _channels(d, "input") > 0 and is_hands_free(str(d.get("name", "")))]
    if not inputs:
        return None, "nenhum headset conectado: usando o padrão do Windows", None
    ident = ""
    if default_output is not None and 0 <= default_output < len(devices):
        ident = headset_id(str(devices[default_output].get("name", "")))
    inputs.sort(key=lambda item: 0 if ident and headset_id(str(item[1].get("name", ""))) == ident else 1)
    index, dev = inputs[0]
    mine = headset_id(str(dev.get("name", "")))
    wake = None
    if dead_count == 1:
        wake = next((i for i, d in mme if _channels(d, "output") > 0 and is_hands_free(str(d.get("name", "")))
                     and headset_id(str(d.get("name", ""))) == mine), None)
    return index, f"{dev.get('name')}: headset em uso", wake


class HeadsetWake:
    """Saída em silêncio na porta Hands-Free: faz o Windows ativar o perfil de chamada para o microfone falar."""

    def __init__(self) -> None:
        self.stream = None

    def start(self, index: int) -> bool:
        import sounddevice as sd

        self.stop()
        try:
            rate = int(sd.query_devices(index)["default_samplerate"])
            self.stream = sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16", device=index,
                                             callback=lambda out, frames, t, status: out.__setitem__(slice(None), bytes(len(out))))
            self.stream.start()
            return True
        except (OSError, ValueError, sd.PortAudioError):
            self.stream = None
            return False

    def stop(self) -> None:
        stream, self.stream = self.stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except OSError:
                pass
