"""Nomes de sites que a pessoa pede como se fossem programas: "abre o Google", "abre o YouTube", "abre o Gmail".

Isso NÃO é um app instalado: é um endereço. O ``open_app`` procurava um programa chamado "YouTube", não achava e dizia que falhou.
Aqui o nome vira um endereço HTTPS fixo da lista abaixo e abre no navegador padrão. Só entra o que está na lista (nenhum
texto da pessoa vira endereço), e o Rafael avisa que abriu o endereço mas não consegue confirmar que a página carregou.
"""
from __future__ import annotations

import re
import unicodedata
import webbrowser
from typing import Callable

SITES: dict[str, str] = {
    "google": "https://www.google.com", "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
    "google drive": "https://drive.google.com", "drive": "https://drive.google.com", "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com", "mapas": "https://maps.google.com", "google docs": "https://docs.google.com",
    "docs": "https://docs.google.com", "google agenda": "https://calendar.google.com", "agenda": "https://calendar.google.com",
    "google tradutor": "https://translate.google.com", "tradutor": "https://translate.google.com",
    "instagram": "https://www.instagram.com", "facebook": "https://www.facebook.com", "twitter": "https://x.com",
    "x": "https://x.com", "linkedin": "https://www.linkedin.com", "github": "https://github.com", "netflix": "https://www.netflix.com",
    "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com", "wikipedia": "https://pt.wikipedia.org",
    "amazon": "https://www.amazon.com.br", "mercado livre": "https://www.mercadolivre.com.br",
    "whatsapp web": "https://web.whatsapp.com", "pinterest": "https://www.pinterest.com", "twitch": "https://www.twitch.tv",
    "reddit": "https://www.reddit.com", "steam": "https://store.steampowered.com", "spotify web": "https://open.spotify.com",
    "ifb": "https://www.ifb.edu.br", "sisu": "https://sisu.mec.gov.br", "enem": "https://enem.inep.gov.br",
    "stack overflow": "https://stackoverflow.com", "notion": "https://www.notion.so",
}
_FILLER = re.compile(r"^(?:o|a|os|as|um|uma)\s+|^(?:site|pagina|página|portal)\s+(?:do|da|de)\s+|^(?:o\s+)?site\s+")


def _norm(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", plain).split())


def site_for(name: str) -> tuple[str, str] | None:
    """(nome limpo, endereço) se o pedido é um site conhecido; None se não for."""
    key = _norm(name)
    for _ in range(3):  # "o site do youtube" -> "youtube"
        stripped = _FILLER.sub("", key)
        if stripped == key:
            break
        key = stripped
    url = SITES.get(key)
    return (key, url) if url else None


def open_site(name: str, opener: Callable[[str], bool] | None = None) -> tuple[bool, str]:
    """Abre o site no navegador padrão. Devolve (abriu, mensagem honesta)."""
    found = site_for(name)
    if found is None:
        return False, ""
    key, url = found
    try:
        launched = bool((opener or webbrowser.open)(url))
    except Exception:  # noqa: BLE001 - sem navegador padrão ou bloqueado pelo sistema
        launched = False
    if not launched:
        return False, f"NÃO consegui abrir {url} no navegador padrão. Não diga que abriu."
    return True, (f"{key.title()}: mandei abrir {url} no navegador padrão. Não consigo confirmar que a página carregou; "
                  "confira a tela.")
