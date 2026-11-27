"""Vozes dos agentes: cada IA da equipe fala com seu timbre (tom, ritmo e volume próprios).

O Windows costuma ter uma voz pt-BR só (Maria). Por isso a diferença vem do tom, da velocidade e do volume;
se você instalar outras vozes pt-BR (Configurações > Hora e idioma > Fala), ponha o trecho do nome em
``voice_hint`` e o agente passa a usar aquela voz. O texto falado vai só pelo stdin do PowerShell.
"""
from __future__ import annotations

import re
import threading
import unicodedata
from typing import Any, Callable

# pitch em semitons (-10..10), rate -6..6, volume 20..100. voice_hint escolhe a voz OneCore: Daniel (masculina)
# ou Maria (feminina). Dois timbres base mais tom e ritmo próprios dão 8 vozes bem diferentes entre si.
PROFILES: dict[str, dict[str, Any]] = {
    # Tons moderados (no máximo ±3 semitons: tom extremo distorce a voz e soa estranho) e ritmo igual ou mais rápido que o normal
    # (nenhum agente fala devagar: antes vários tinham ritmo negativo e a fala arrastava).
    "JARVIS": {"pitch": -1, "rate": 2, "volume": 100, "voice_hint": "Daniel"},
    "OFICINA": {"pitch": 1, "rate": 3, "volume": 100, "voice_hint": "Daniel"},
    "ESCUDO": {"pitch": -3, "rate": 1, "volume": 100, "voice_hint": "Daniel"},
    "VISAO": {"pitch": -2, "rate": 2, "volume": 95, "voice_hint": "Daniel"},
    "EDITH": {"pitch": 1, "rate": 2, "volume": 100, "voice_hint": "Maria"},
    "SEXTA-FEIRA": {"pitch": 3, "rate": 4, "volume": 100, "voice_hint": "Maria"},
    "FAXINA": {"pitch": -2, "rate": 1, "volume": 90, "voice_hint": "Maria"},
    "PULSO": {"pitch": 2, "rate": 5, "volume": 100, "voice_hint": "Maria"},
    "GRANDE SABIO": {"pitch": -3, "rate": 0, "volume": 100, "voice_hint": "Daniel"},  # o mais grave e calmo, sem arrastar
}

# como o reconhecimento de voz costuma escrever cada nome (sem acento, minúsculo)
ALIASES: dict[str, str] = {
    "jarvis": "JARVIS", "jarves": "JARVIS", "garvis": "JARVIS", "jarbas": "JARVIS", "jarvi": "JARVIS",
    "edith": "EDITH", "e dith": "EDITH",  # "edite/edit" ficam de fora: confundem com o verbo editar
    "sexta feira": "SEXTA-FEIRA", "sexta-feira": "SEXTA-FEIRA", "friday": "SEXTA-FEIRA",
    "visao": "VISAO", "vision": "VISAO", "vizao": "VISAO",
    "pulso": "PULSO", "faxina": "FAXINA", "oficina": "OFICINA", "escudo": "ESCUDO",
    "grande sabio": "GRANDE SABIO", "sabio": "GRANDE SABIO", "grande sabia": "GRANDE SABIO",
}
_LEADS = r"(?:ei|oi|ola|e ai|chama(?:r)?|chame|fala com|fale com|passa para|passe para|pergunta (?:para|pra) (?:a|o)?|manda (?:a|o)?)?"


def _norm(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9\- ]", " ", plain).split())


def parse_call(text: str) -> tuple[str, str] | None:
    """(agente, resto da frase) se a frase chama um agente pelo nome no começo: "EDITH, posso apagar isso?"."""
    plain = _norm(text)
    names = sorted((_norm(a) for a in ALIASES), key=len, reverse=True)
    pattern = rf"^{_LEADS}\s*(?:a |o |com a |com o )?({'|'.join(re.escape(n) for n in names)})\b[ ,:]*(.*)$"
    match = re.match(pattern, plain)
    if not match:
        return None
    agent = next(v for k, v in ALIASES.items() if _norm(k) == match.group(1))
    return agent, match.group(2).strip()


class AgentVoices:
    """Uma voz do Windows por agente, aberta só quando ele fala pela primeira vez."""

    def __init__(self, factory: Callable[..., Any] | None = None) -> None:
        self._factory = factory
        self._voices: dict[str, Any] = {}
        self._lock = threading.Lock()

    def _voice(self, agent: str) -> Any:
        with self._lock:
            voice = self._voices.get(agent)
            if voice is None:
                factory = self._factory
                profile = dict(PROFILES.get(agent, PROFILES["JARVIS"]))
                if factory is None:
                    from core.local_voice import LocalVoice as factory, onecore_voice_names

                    profile["engine"] = "onecore" if any(profile["voice_hint"].lower() in n.lower() for n in onecore_voice_names()) else "sapi"
                voice = factory(**profile)
                self._voices[agent] = voice
            return voice

    def say(self, agent: str, text: str) -> bool:
        """Fala com a voz do agente. Corta qualquer outro agente que ainda esteja falando (um de cada vez)."""
        if agent not in PROFILES:
            return False
        try:
            from core.local_voice import speakable

            line = speakable(text)  # só as primeiras frases: relatório inteiro vai para a tela, não para a voz
            if not line:
                return False
            self.stop(except_agent=agent)
            return bool(self._voice(agent).say(line))
        except (RuntimeError, OSError):
            return False  # fora do Windows ou sem PowerShell: segue só por texto

    def stop(self, except_agent: str = "") -> None:
        with self._lock:
            voices = [v for a, v in self._voices.items() if a != except_agent]
        for voice in voices:
            voice.stop()

    @property
    def speaking(self) -> bool:
        with self._lock:
            return any(v.speaking for v in self._voices.values())


_VOICES: AgentVoices | None = None


def voices() -> AgentVoices:
    global _VOICES
    if _VOICES is None:
        _VOICES = AgentVoices()
    return _VOICES
