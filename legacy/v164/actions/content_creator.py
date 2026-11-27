"""Geração local e responsável de pacotes de conteúdo para TikTok e YouTube.

O módulo não publica, não compra anúncios, não manipula engajamento e não promete
visualizações ou renda. Quando um backend LLM local estiver configurado, ele pode
melhorar as sugestões; caso contrário, usa um fallback determinístico e leve.
"""
from __future__ import annotations

import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from typing import Any

try:
    from core.llm_client import call_llm_text
except Exception:  # pragma: no cover - instalação mínima
    call_llm_text = None


_PLATFORMS = {
    "tiktok": "tiktok",
    "tik tok": "tiktok",
    "youtube": "youtube",
    "youtube long": "youtube",
    "youtube_long": "youtube",
    "youtube shorts": "youtube_shorts",
    "shorts": "youtube_shorts",
}

_MAX_TOPIC = 1200
_MAX_TITLE = 100
_MAX_DESCRIPTION = 5000
_MAX_SCRIPT = 8000
_MAX_HASHTAGS = 8

_BLOCKED_PROMISES = (
    "garantia de viral",
    "viral garantido",
    "ganhe dinheiro garantido",
    "renda garantida",
    "100% garantido",
    "fique rico rápido",
    "fique rico rapido",
)


def _clean(value: Any, limit: int = 1000) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _normalize_platform(value: Any) -> str | None:
    raw = _clean(value, 40).lower().replace("-", " ").replace("_", " ").replace(".", " ")
    if not raw:
        return "tiktok"
    return _PLATFORMS.get(raw)


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "sim", "yes", "y", "on"}:
            return True
        if normalized in {"false", "0", "não", "nao", "no", "n", "off"}:
            return False
    return default


def _bounded_duration(value: Any, default: int = 60) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        parsed = default
    return max(1, min(parsed, 3600))


def _words(topic: str) -> list[str]:
    words = re.findall(r"[\wÀ-ÿ]{3,}", topic.lower(), flags=re.UNICODE)
    seen: set[str] = set()
    result: list[str] = []
    for word in words:
        if word in {"para", "como", "uma", "com", "que", "dos", "das", "sobre", "este", "esta"}:
            continue
        if word not in seen:
            seen.add(word)
            result.append(word)
    return result[:4]


def _hashtag(value: str) -> str:
    value = re.sub(r"[^\wÀ-ÿ]", "", value, flags=re.UNICODE)
    return f"#{value[:40]}" if value else ""


def _hashtags(topic: str, platform: str, limit: int = _MAX_HASHTAGS) -> list[str]:
    values = [_hashtag(word) for word in _words(topic)]
    values += {
        "tiktok": ["#TikTokBrasil", "#Criadores", "#Dica"],
        "youtube_shorts": ["#Shorts", "#YouTubeBrasil", "#Criadores"],
        "youtube": ["#YouTubeBrasil", "#Criadores", "#ConteudoOriginal"],
    }[platform]
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        if item and item.lower() not in seen:
            result.append(item)
            seen.add(item.lower())
        if len(result) >= limit:
            break
    return result


def _safe_text(value: Any, limit: int, fallback: str = "") -> str:
    text = _clean(value, limit)
    lowered = text.lower()
    for blocked in _BLOCKED_PROMISES:
        if blocked in lowered:
            text = re.sub(re.escape(blocked), "resultado depende do conteúdo e da audiência", text, flags=re.IGNORECASE)
    return text or fallback


def _fallback_package(
    topic: str,
    platform: str,
    audience: str,
    tone: str,
    content_type: str,
    duration_seconds: int,
    include_cta: bool,
    synthetic: bool,
) -> dict[str, Any]:
    subject = topic.rstrip(".!?") or "este tema"
    words = _words(subject)
    keyword = words[0] if words else "tema"
    if platform == "youtube":
        titles = [
            f"{subject}: guia prático para começar",
            f"O que realmente funciona em {subject}",
            f"{subject} explicado de forma simples",
            f"3 erros comuns ao lidar com {subject}",
            f"Vale a pena aprender {subject}?",
        ]
    elif platform == "youtube_shorts":
        titles = [
            f"{subject} em menos de um minuto",
            f"O erro que quase todo mundo comete em {keyword}",
            f"Você sabia disso sobre {subject}?",
            f"Uma dica rápida de {subject}",
            f"Antes de tentar {subject}, veja isto",
        ]
    else:
        titles = [
            f"Você está fazendo {subject} do jeito errado?",
            f"A dica mais simples sobre {subject}",
            f"3 coisas que eu aprendi sobre {subject}",
            f"Pare e veja isto antes de {subject}",
            f"{subject}: explicado sem complicação",
        ]
    titles = [_safe_text(title, _MAX_TITLE) for title in titles]
    cta = "Comente sua dúvida e salve para consultar depois." if include_cta else ""
    description = _safe_text(
        f"Neste vídeo, vamos falar sobre {subject}. A ideia é explicar o assunto de forma clara para {audience or 'quem está começando'}, com um tom {tone or 'direto'} e exemplos práticos. "
        f"Use as informações como ponto de partida e confira fontes confiáveis quando o tema exigir. {cta}",
        _MAX_DESCRIPTION,
    )
    hook = f"Se você quer entender {subject}, fique até o final porque vou resumir o ponto mais importante."
    body = (
        f"1. Apresente o problema ou a pergunta central sobre {subject}.\n"
        f"2. Explique o conceito principal com um exemplo concreto.\n"
        f"3. Mostre uma aplicação prática e uma limitação para evitar interpretações exageradas."
    )
    script = _safe_text(f"Gancho: {hook}\n\nDesenvolvimento:\n{body}\n\nCTA: {cta or 'Convide a pessoa a comentar uma pergunta relacionada.'}", _MAX_SCRIPT)
    disclosure = "Inclua uma sinalização de conteúdo sintético/IA se houver imagens, voz ou vídeo gerados ou alterados por IA." if synthetic else "Não há necessidade automática de sinalização de IA; revise se houver material sintético no vídeo final."
    return {
        "titles": titles,
        "description": description,
        "caption": description[:2200],
        "hashtags": _hashtags(subject, platform),
        "hook": hook,
        "script": script,
        "call_to_action": cta or "Comente sua dúvida e salve para consultar depois.",
        "disclosure": disclosure,
        "content_type": content_type or "educativo",
        "duration_seconds": max(1, min(int(duration_seconds or 60), 3600)),
        "audience": audience or "público geral",
        "tone": tone or "direto",
    }


def _is_local_llm_url(value: Any) -> bool:
    try:
        parsed = urlparse(str(value or "").strip())
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme not in {"http", "https"} or not host:
            return False
        if host in {"localhost", "ip6-localhost"} or host.endswith(".local"):
            return True
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return bool(address.is_loopback or address.is_private or address.is_link_local)
    except (TypeError, ValueError):
        return False


def _local_backend_configured() -> bool:
    try:
        config_path = Path(__file__).resolve().parents[1] / "config" / "api_keys.json"
        data = json.loads(config_path.read_text(encoding="utf-8"))
        provider = str(data.get("llm_provider", "")).strip().lower()
        url = data.get("llm_url")
        return (
            provider in {"ollama", "openai", "lmstudio", "localai", "jan", "llamacpp"}
            and bool(data.get("llm_model"))
            and _is_local_llm_url(url)
        )
    except (OSError, ValueError, TypeError):
        return False


def _extract_json(text: str) -> dict[str, Any] | None:
    raw = str(text or "").strip()
    if not raw:
        return None
    candidates = [raw]
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if match:
        candidates.append(match.group(0))
    for candidate in candidates:
        try:
            data = json.loads(candidate)
            return data if isinstance(data, dict) else None
        except (json.JSONDecodeError, TypeError):
            continue
    return None


def _llm_package(topic: str, platform: str, audience: str, tone: str, content_type: str, duration_seconds: int, include_cta: bool, synthetic: bool) -> dict[str, Any] | None:
    if call_llm_text is None or not _local_backend_configured():
        return None
    prompt = f"""Gere um pacote de conteúdo em JSON válido para {platform}.
Tema: {topic}
Público: {audience or 'público geral'}
Tom: {tone or 'direto'}
Tipo: {content_type or 'educativo'}
Duração aproximada: {duration_seconds} segundos
Incluir CTA: {'sim' if include_cta else 'não'}
Conteúdo sintético/IA no vídeo: {'sim' if synthetic else 'não'}

Retorne somente JSON com estas chaves e tipos:
{{"titles":["5 títulos curtos"],"description":"descrição","caption":"legenda","hashtags":["#tag"],"hook":"gancho","script":"roteiro com gancho, desenvolvimento e encerramento","call_to_action":"CTA","disclosure":"aviso de IA quando necessário"}}

Regras: seja relevante ao tema; não prometa viralização, dinheiro ou resultados; não incentive spam, compra de seguidores, engajamento falso ou cópia; não invente estatísticas; use hashtags relacionadas; respeite direitos autorais; escreva em português brasileiro."""
    try:
        text = call_llm_text(
            prompt,
            system="Você é um estrategista ético de conteúdo. Entregue JSON válido, claro e acionável, sem promessas garantidas.",
            timeout=45,
        )
        return _extract_json(text)
    except Exception:
        return None


def _normalize_package(data: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    result = dict(fallback)
    raw_titles = data.get("titles")
    if isinstance(raw_titles, str):
        raw_titles = [raw_titles]
    if not isinstance(raw_titles, list):
        raw_titles = fallback["titles"]
    result["titles"] = [
        _safe_text(item, _MAX_TITLE)
        for item in raw_titles
        if _safe_text(item, _MAX_TITLE)
    ][:5]
    if not result["titles"]:
        result["titles"] = fallback["titles"]
    result["description"] = _safe_text(data.get("description"), _MAX_DESCRIPTION, fallback["description"])
    result["caption"] = _safe_text(data.get("caption"), 2200, result["description"][:2200])
    result["hashtags"] = []
    raw_hashtags = data.get("hashtags")
    if isinstance(raw_hashtags, str):
        raw_hashtags = [raw_hashtags]
    if not isinstance(raw_hashtags, list):
        raw_hashtags = fallback["hashtags"]
    for item in raw_hashtags:
        tag = _hashtag(str(item).lstrip("#"))
        if tag and tag.lower() not in {x.lower() for x in result["hashtags"]}:
            result["hashtags"].append(tag)
        if len(result["hashtags"]) >= _MAX_HASHTAGS:
            break
    if not result["hashtags"]:
        result["hashtags"] = fallback["hashtags"]
    result["hook"] = _safe_text(data.get("hook"), 1000, fallback["hook"])
    result["script"] = _safe_text(data.get("script"), _MAX_SCRIPT, fallback["script"])
    result["call_to_action"] = _safe_text(data.get("call_to_action"), 500, fallback["call_to_action"])
    result["disclosure"] = _safe_text(data.get("disclosure"), 800, fallback["disclosure"])
    return result


def _policy_check(package: dict[str, Any], platform: str, synthetic: bool) -> dict[str, Any]:
    text = " ".join(str(package.get(key, "")) for key in ("titles", "description", "caption", "script", "call_to_action")).lower()
    warnings: list[str] = []
    if any(term in text for term in ("compre seguidores", "seguidores falsos", "bot de views", "engajamento falso")):
        warnings.append("Remova qualquer sugestão de manipulação de métricas ou engajamento falso.")
    if any(term in text for term in _BLOCKED_PROMISES):
        warnings.append("Não publique promessas garantidas de viralização ou renda.")
    if synthetic:
        warnings.append("Revise a sinalização de conteúdo sintético/IA exigida pela plataforma e pelo contexto do vídeo.")
    warnings.append("Revise originalidade, direitos autorais, créditos e afirmações factuais antes de publicar.")
    return {
        "platform": platform,
        "safe_to_draft": not any("manipulação" in warning for warning in warnings),
        "warnings": warnings,
        "review_required": True,
        "publishing": False,
        "monetization": "possibilidade condicionada às regras e ao desempenho; sem garantia de renda",
    }


def generate_content_package(
    topic: str,
    platform: str = "tiktok",
    audience: str = "",
    tone: str = "direto",
    content_type: str = "educativo",
    duration_seconds: int = 60,
    include_cta: bool = True,
    synthetic: bool = False,
    use_local_llm: bool = True,
) -> dict[str, Any]:
    topic = _clean(topic, _MAX_TOPIC)
    if not topic:
        return {"ok": False, "message": "Informe o tema do vídeo antes de gerar o pacote."}
    platform = _normalize_platform(platform)
    if platform is None:
        return {
            "ok": False,
            "message": "Plataforma não suportada. Use tiktok, youtube ou youtube_shorts.",
            "supported_platforms": ["tiktok", "youtube", "youtube_shorts"],
        }
    duration_seconds = _bounded_duration(duration_seconds)
    audience = _clean(audience, 200)
    tone = _clean(tone, 80)
    content_type = _clean(content_type, 80)
    include_cta = _as_bool(include_cta, True)
    synthetic = _as_bool(synthetic, False)
    fallback = _fallback_package(topic, platform, audience, tone, content_type, duration_seconds, include_cta, synthetic)
    package = _llm_package(topic, platform, audience, tone, content_type, duration_seconds, include_cta, synthetic) if _as_bool(use_local_llm, True) else None
    package = _normalize_package(package or {}, fallback)
    mode = "local_llm" if package and package != fallback else "fallback_local"
    policy = _policy_check(package, platform, bool(synthetic))
    return {
        "ok": True,
        "mode": mode,
        "platform": platform,
        "package": package,
        "policy": policy,
        "message": "Pacote criado localmente. Revise títulos, descrição, hashtags, direitos autorais e aviso de IA antes de publicar.",
    }


def content_creator(parameters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatcher público para criação de conteúdo, sem publicar nas plataformas."""
    params = parameters or {}
    action = _clean(params.get("action", "generate"), 40).lower()
    if action not in {"generate", "create", "package", "metadata", "script"}:
        if action == "checklist":
            platform = _normalize_platform(params.get("platform", "tiktok"))
            if platform is None:
                return {"ok": False, "message": "Plataforma não suportada. Use tiktok, youtube ou youtube_shorts."}
            return {"ok": True, "platform": platform, "review_required": True, "checklist": [
                "O vídeo é original ou tem transformação/comentário substancial?",
                "As imagens, músicas, vozes e clipes têm licença ou autorização?",
                "Título, descrição e hashtags descrevem o conteúdo sem promessas garantidas?",
                "Há aviso de conteúdo sintético/IA quando necessário?",
                "Você revisou o vídeo e aprovou a publicação manualmente?",
            ]}
        return {"ok": False, "message": "Ação inválida. Use generate, package, metadata, script ou checklist."}
    return generate_content_package(
        topic=params.get("topic", ""),
        platform=params.get("platform", "tiktok"),
        audience=params.get("audience", ""),
        tone=params.get("tone", "direto"),
        content_type=params.get("content_type", "educativo"),
        duration_seconds=params.get("duration_seconds", 60),
        include_cta=params.get("include_cta", True),
        synthetic=params.get("synthetic", False),
        use_local_llm=params.get("use_local_llm", True),
    )
