"""Explorar um site de verdade: abre a página, acha os links que importam para a pergunta e lê esses também.

Serve para "olha o site do IFB e acha a 3ª chamada": a busca só dá o ponto de partida; aqui o Rafael segue os links da
própria página (chamada, resultado, edital, convocação, cronograma...) dentro do MESMO site, prefere os do ano atual e
devolve o texto das melhores páginas mais a lista dos links encontrados (para você abrir se alguma estiver bloqueada).

Segurança: só endereços públicos (``is_public_url``), só o mesmo site, profundidade 1, no máximo 5 páginas, tamanho e
tempo limitados, nada de login/arquivos. Todo texto lido é dado não confiável.
"""
from __future__ import annotations

import html as html_lib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable
from urllib.parse import urljoin, urlparse

from core.research_sources import BOT_WALL, host_of, recency_adjust, year_of

KEYWORDS = ("chamada", "resultado", "edital", "convoca", "matricula", "matrícula", "cronograma", "inscri", "selecao", "seleção",
            "processo seletivo", "classifica", "lista", "retifica", "aviso", "comunicado", "vagas", "gabarito", "homologa")
SKIP = re.compile(r"(login|entrar|signin|auth|logout|cadastr|mailto:|tel:|javascript:|whatsapp|facebook|instagram|twitter|youtube|"
                  r"\.(pdf|zip|rar|docx?|xlsx?|jpe?g|png|gif|mp4|mp3)(\?|$))", re.I)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Rafael-Research/1.0"}
MAX_LINKS = 400

FetchHtml = Callable[[str], str]
FetchText = Callable[[str], str]


def default_fetch_html(url: str, max_bytes: int = 1_200_000) -> str:
    from core import privacy
    from core.deep_research import is_public_url

    if not is_public_url(url) or privacy.url_block_reason(url):
        return ""
    try:
        import requests

        resp = requests.get(url, headers=UA, timeout=8, stream=True)
        resp.raise_for_status()
        if "html" not in resp.headers.get("content-type", "html").lower():
            return ""
        raw = resp.raw.read(max_bytes, decode_content=True)
        return raw.decode(resp.encoding or "utf-8", errors="ignore")
    except (OSError, ValueError):
        return ""


def _site_key(host: str) -> str:
    """"campus.ifb.edu.br" e "www.ifb.edu.br" -> "ifb.edu.br" (domínio registrável, com sufixos .xx.br)."""
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"com", "edu", "gov", "org", "net", "jus", "leg", "mil", "mp", "def"} and parts[-1] == "br":
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def extract_links(page: str, base_url: str) -> list[tuple[str, str]]:
    """[(url absoluta, texto do link)] sem repetir, só http(s)."""
    out, seen = [], set()
    for href, label in re.findall(r'<a\b[^>]*?href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.S | re.I)[:MAX_LINKS * 2]:
        url = urljoin(base_url, html_lib.unescape(href.strip())).split("#")[0]
        text = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", label)).split())
        if url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            out.append((url, text[:160]))
    return out[:MAX_LINKS]


def score_link(url: str, text: str, wanted: set[str], now: float | None = None) -> float:
    blob = (text + " " + urlparse(url).path.replace("-", " ").replace("_", " ")).lower()
    words = set(re.findall(r"[a-z0-9]{3,}", blob))
    score = len(wanted & words) / (len(wanted) or 1)
    score += 0.3 * sum(1 for k in KEYWORDS if k in blob)
    score += recency_adjust(year_of(blob), now) * 2
    return score


def explore_site(start_url: str, question: str, fetch_html: FetchHtml | None = None, fetch_text: FetchText | None = None,
                 limit: int = 4, now: float | None = None) -> dict:
    """Lê a página inicial e as ``limit`` páginas mais relevantes do mesmo site."""
    from core.deep_research import default_fetch, terms

    fetch_html = fetch_html or default_fetch_html
    fetch_text = fetch_text or default_fetch
    page = fetch_html(start_url)
    if not page:
        return {"ok": False, "start": start_url, "pages": [], "links": [], "blocked": False, "message": "Não consegui abrir o site."}
    if BOT_WALL.search(page[:3000]):
        return {"ok": False, "start": start_url, "pages": [], "links": [], "blocked": True,
                "message": "O site bloqueia leitura automática; abra no navegador."}
    wanted = set(terms(question))
    site = _site_key(host_of(start_url))
    ranked = []
    for url, text in extract_links(page, start_url):
        if _site_key(host_of(url)) != site or SKIP.search(url) or url.rstrip("/") == start_url.rstrip("/"):
            continue
        ranked.append((score_link(url, text, wanted, now), url, text))
    ranked.sort(key=lambda item: -item[0])
    top = [item for item in ranked if item[0] > 0.3][:limit]
    with ThreadPoolExecutor(max_workers=4) as pool:
        texts = list(pool.map(lambda item: _safe(fetch_text, item[1]), top))
    pages = [{"url": url, "title": label or url, "text": text, "score": round(score, 2)}
             for (score, url, label), text in zip(top, texts) if text]
    return {"ok": True, "start": start_url, "pages": pages, "blocked": False,
            "links": [{"title": label, "url": url} for score, url, label in top],
            "message": f"Explorei {host_of(start_url)}: {len(pages)} página(s) lida(s) de {len(top)} links relevantes."}


def _safe(fetch: FetchText, url: str) -> str:
    try:
        return fetch(url) or ""
    except (OSError, ValueError):
        return ""
