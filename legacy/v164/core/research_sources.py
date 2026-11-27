"""Confiança das fontes, anos e datas dos textos, e os sites que a pessoa costuma mandar.

Tudo aqui é regra simples e testável (sem rede e sem LLM):
* ``trust(url)``: nota de 0 a 1 e um rótulo (oficial, imprensa, referência, rede social/arquivo, outro);
* ``years_in`` / ``extract_dates``: o ano e as datas que aparecem no texto, para não confundir a chamada de 2025 com a de 2026;
* ``lookalike_reason``: avisa quando um site usa o nome de um órgão oficial sem ser o domínio oficial (golpe);
* ``learn_urls`` / ``favorite_domains``: os sites que você manda de exemplo viram favoritos da pesquisa (``memory/research_sites.json``).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SITES_PATH = ROOT / "memory" / "research_sites.json"

OFFICIAL_SUFFIXES = (".gov.br", ".edu.br", ".jus.br", ".leg.br", ".mil.br", ".mp.br", ".def.br", ".gov", ".edu", ".int")
EXAMS_BOARDS = ("cebraspe.org.br", "fgv.br", "vunesp.com.br", "ibfc.org.br", "fundatec.org.br", "cesgranrio.org.br",
                "quadrix.org.br", "institutoaocp.org.br", "idecan.org.br", "consulplan.net", "fcc.org.br", "inep.gov.br")
PRESS = ("g1.globo.com", "globo.com", "folha.uol.com.br", "estadao.com.br", "agenciabrasil.ebc.com.br", "correiobraziliense.com.br",
         "metropoles.com", "cnnbrasil.com.br", "uol.com.br", "bbc.com", "bbc.co.uk", "reuters.com", "apnews.com", "oglobo.globo.com")
REFERENCE = ("wikipedia.org", "britannica.com", "nature.com", "who.int", "scielo.br")
LOW = ("scribd.com", "instagram.com", "facebook.com", "tiktok.com", "youtube.com", "youtu.be", "x.com", "twitter.com", "reddit.com",
       "pinterest.com", "quora.com", "blogspot.com", "wordpress.com", "medium.com", "linkedin.com", "kwai.com", "t.me")
SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rebrand.ly", "shorturl.at")
# nomes de órgãos que golpistas imitam: se aparecem no endereço de um site não oficial, é suspeito
BRAND_TOKENS = ("ifb", "inep", "enem", "sisu", "prouni", "fies", "receita", "inss", "detran", "gov", "mec", "caixa", "bancodobrasil")

# onde procurar primeiro, por sigla (a pessoa pode ensinar mais mandando links)
SEED_SITES = {"ifb": ["ifb.edu.br", "processoseletivo.ifb.edu.br", "candidato.ifb.edu.br"], "inep": ["gov.br/inep"],
              "sisu": ["sisu.mec.gov.br"], "enem": ["gov.br/inep"]}

LABELS = {"official": "oficial", "press": "imprensa", "reference": "referência", "low": "rede social/arquivo", "other": "outro"}
MONTHS = {"janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
          "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.I)
# Muro anti-robô (Radware, Cloudflare...): o site NÃO quer leitura automática. O Rafael respeita: não contorna, avisa
# e manda a pessoa abrir no navegador dela.
BOT_WALL = re.compile(r"(you are a bot|made us think that you are a bot|verify you are human|access denied|captcha|radware|"
                      r"shieldsquare|perfdrive|just a moment|attention required|cloudflare ray id)", re.I)


def host_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _has(host: str, names: tuple[str, ...]) -> bool:
    return any(host == n or host.endswith("." + n) for n in names)


def trust(url: str) -> tuple[float, str, str]:
    """(nota 0-1, tipo, rótulo em português)."""
    host = host_of(url)
    if _has(host, EXAMS_BOARDS):
        return 0.9, "official", LABELS["official"]
    if host.endswith(OFFICIAL_SUFFIXES):
        return 1.0, "official", LABELS["official"]
    if _has(host, PRESS):
        return 0.7, "press", LABELS["press"]
    if _has(host, REFERENCE):
        return 0.6, "reference", LABELS["reference"]
    if _has(host, LOW):
        return 0.2, "low", LABELS["low"]
    return 0.4, "other", LABELS["other"]


def lookalike_reason(url: str) -> str:
    """Motivo de desconfiança (golpe/imitação) ou vazio. Heurística: avisa, não bloqueia."""
    parsed = urlparse(url)
    host = host_of(url)
    score, kind, _ = trust(url)
    if _has(host, SHORTENERS):
        return "link encurtado: esconde o destino"
    if "xn--" in host:
        return "endereço com caracteres disfarçados (punycode)"
    if kind not in ("official",) and any(re.search(rf"(^|[.-]){t}([.-]|$)", host) for t in BRAND_TOKENS):
        return f"usa o nome de um órgão oficial ({host}) mas não é domínio oficial"
    if parsed.scheme == "http" and kind != "official":
        return "sem HTTPS"
    if host.count("-") >= 3:
        return "endereço com muitos hífens, comum em sites falsos"
    return ""


def years_in(text: str) -> list[int]:
    return sorted({int(y) for y in re.findall(r"(?<!\d)(20[0-3]\d)(?!\d)", str(text or ""))})


def extract_dates(text: str, now: float | None = None, limit: int = 6) -> list[str]:
    """Datas como 12/12/2026, 12/12 ou "12 de dezembro de 2026" -> texto normalizado (dd/mm[/aaaa])."""
    text = str(text or "")
    found: list[str] = []
    for d, m, y in re.findall(r"(?<!\d)(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?!\d)", text):
        if 1 <= int(d) <= 31 and 1 <= int(m) <= 12:
            found.append(f"{int(d):02d}/{int(m):02d}" + (f"/{y}" if y else ""))
    for d, month, y in re.findall(r"(?<!\d)(\d{1,2})\s+de\s+([a-zçã]+)(?:\s+de\s+(\d{4}))?", text, re.I):
        number = MONTHS.get(month.lower())
        if number and 1 <= int(d) <= 31:
            found.append(f"{int(d):02d}/{number:02d}" + (f"/{y}" if y else ""))
    out: list[str] = []
    for item in found:
        if item not in out:
            out.append(item)
    return out[:limit]


def year_of(*texts: str) -> int:
    """O ano mais recente citado (0 se nenhum)."""
    years = [y for t in texts for y in years_in(t)]
    return max(years) if years else 0


def recency_adjust(year: int, now: float | None = None) -> float:
    """Bônus/penalidade por ano: conteúdo do ano atual ou próximo sobe; de dois anos atrás para trás desce."""
    current = int(time.strftime("%Y", time.localtime(now or time.time())))
    if year == 0:
        return 0.0
    if year >= current:
        return 0.15
    if year == current - 1:
        return -0.05
    return -0.3


# ---------------------------------------------------------------- sites que a pessoa manda
def extract_urls(text: str) -> list[str]:
    return [u.rstrip(".,;:!?") for u in URL_RE.findall(str(text or ""))][:5]


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def learn_urls(text: str, path: Path | None = None) -> list[str]:
    """Guarda o domínio dos links que a pessoa mandou (até 30) como favoritos da pesquisa."""
    path = Path(path or SITES_PATH)
    hosts = [h for h in (host_of(u) for u in extract_urls(text)) if h and not _has(h, SHORTENERS)]
    if not hosts:
        return []
    data = _load(path)
    sites = data.get("sites", {}) if isinstance(data.get("sites"), dict) else {}
    for host in hosts:
        entry = sites.get(host, {"count": 0})
        sites[host] = {"count": int(entry.get("count", 0)) + 1, "last": time.strftime("%Y-%m-%d")}
    for old in sorted(sites, key=lambda h: sites[h].get("last", ""))[:-30]:
        sites.pop(old, None)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"sites": sites}, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return hosts


def favorite_domains(question: str = "", path: Path | None = None) -> list[str]:
    """Domínios para olhar primeiro: links na própria pergunta, siglas conhecidas (IFB...) e os que você já mandou."""
    out = [host_of(u) for u in extract_urls(question)]
    words = set(re.findall(r"[a-z0-9]+", question.lower()))
    for key, hosts in SEED_SITES.items():
        if key in words:
            out += [h.split("/")[0] for h in hosts]
    saved = _load(Path(path or SITES_PATH)).get("sites", {})
    out += sorted(saved, key=lambda h: -int(saved[h].get("count", 0)))[:6] if isinstance(saved, dict) else []
    return list(dict.fromkeys(h for h in out if h))
