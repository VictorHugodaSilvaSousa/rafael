"""
Local LLM client for MARK XL.

Supports two backends — selected via  "llm_provider"  in config/api_keys.json:

  "llm_provider": "ollama"   (default)
        Uses Ollama's native /api/chat endpoint.
        Download: https://ollama.com
        Default port: 11434

  "llm_provider": "openai"
        Uses any OpenAI-compatible server: LM Studio, Jan, LocalAI,
        llama.cpp server, vLLM, etc.
        LM Studio download: https://lmstudio.ai   (default port: 1234)
        Set  "llm_url": "http://localhost:1234"  in config.
        Note: tool-calling support depends on the model; use a model that
        supports function/tool calls (e.g. Qwen2.5, Llama-3.1, Mistral).
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Generator

import requests

# Matches a sentence boundary: [.!?] followed by whitespace, or a blank line.
# Avoids splitting on decimals (3.5) because those have no space after the dot.
_SENT_END = re.compile(r'(?<=[.!?])\s+|(?<=\n)\s*\n')

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR    = get_base_dir()
CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"

_DEFAULTS = {
    "llm_url":        "http://localhost:11434",
    "llm_model":      "llama3.2",
    "llm_provider":   "ollama",   # "ollama" | "openai"
    # Keep local models briefly after a request instead of pinning them forever.
    # Use -1 only as an explicit opt-in when the PC has enough RAM.
    "llm_keep_alive": "30s",
}
_CONFIG_CACHE: dict | None = None
_CONFIG_CACHE_KEY: tuple[str, int, int] | None = None
_HTTP_SESSION = requests.Session()
_MODEL_CACHE: dict[str, tuple[float, list[str]]] = {}
_OLLAMA_RESTART_AT = 0.0
_MODEL_CACHE_TTL = 10.0
_RESTART_COOLDOWN = 15.0


def get_llm_provider() -> str:
    """Returns 'ollama' or 'openai' (covers LM Studio, LocalAI, Jan, etc.)."""
    raw = _load_config().get("llm_provider", "ollama").strip().lower()
    return "openai" if raw in ("openai", "lmstudio", "localai", "jan", "llamacpp") else "ollama"


def _load_config() -> dict:
    """Load config once per file version, avoiding disk I/O on every LLM call."""
    global _CONFIG_CACHE, _CONFIG_CACHE_KEY
    try:
        stat = CONFIG_PATH.stat()
        key = (str(CONFIG_PATH), stat.st_mtime_ns, stat.st_size)
    except OSError:
        _CONFIG_CACHE = {}
        _CONFIG_CACHE_KEY = None
        return {}
    if _CONFIG_CACHE_KEY == key and _CONFIG_CACHE is not None:
        return dict(_CONFIG_CACHE)
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError, TypeError):
        data = {}
    _CONFIG_CACHE = data
    _CONFIG_CACHE_KEY = key
    return dict(data)


def ensure_ollama_running(timeout: int = 15) -> bool:
    """
    For Ollama: ping /api/tags; auto-launch 'ollama serve' if not running.
    For OpenAI-compatible providers: just ping /v1/models (server must be started manually).
    Returns True if the LLM server is reachable.
    """
    url, _   = get_llm_settings()
    provider = get_llm_provider()

    if provider == "openai":
        # OpenAI-compatible servers (LM Studio, LocalAI, etc.) must be started
        # by the user — we just check if they're reachable.
        health = f"{url}/v1/models"
        try:
            ok = _HTTP_SESSION.get(health, timeout=5).status_code == 200
            if ok:
                print(f"[LLM] OpenAI-compatible server reachable at {url}")
            else:
                print(f"[LLM] Server at {url} returned non-200.  Is it running?")
            return ok
        except Exception as e:
            print(
                f"[LLM] Cannot reach OpenAI-compatible server at {url}.\n"
                "      Make sure LM Studio / LocalAI / Jan is running and the server is started."
            )
            return False

    # ── Ollama ──────────────────────────────────────────────────────────────
    health = f"{url}/api/tags"

    def _is_up() -> bool:
        try:
            return _HTTP_SESSION.get(health, timeout=2.5).status_code == 200
        except Exception:
            return False

    if _is_up():
        return True

    global _OLLAMA_RESTART_AT
    now = time.monotonic()
    if now - _OLLAMA_RESTART_AT < _RESTART_COOLDOWN:
        return False
    _OLLAMA_RESTART_AT = now
    print("[LLM] Ollama not running — launching 'ollama serve'…")
    try:
        kwargs: dict = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        subprocess.Popen(["ollama", "serve"], **kwargs)
    except FileNotFoundError:
        print("[LLM] 'ollama' command not found. Install Ollama from https://ollama.com")
        return False
    except Exception as e:
        print(f"[LLM] Could not launch Ollama: {e}")
        return False

    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(1.0)
        if _is_up():
            print("[LLM] Ollama started successfully.")
            return True

    print("[LLM] Ollama did not respond within the timeout.")
    return False


def warmup_model(system_prompt: str | None = None) -> bool:
    """
    Pre-load the model AND prime Ollama's KV prefix cache.

    Why the system_prompt matters
    ─────────────────────────────
    Ollama caches the KV attention state of the prompt prefix across requests.
    If warmup includes the same system prompt that real requests will use, Ollama
    evaluates those tokens ONCE at startup.  Every subsequent request only needs
    to evaluate the small delta (user message ± time context) instead of the full
    300-500 token system prompt → drops first-token latency from ~17 s to <1 s.

    Pass the *static* part of the system prompt (the JARVIS protocol text, without
    timestamps or per-minute context) so the prefix stays valid across calls.
    """
    url, model = get_llm_settings()
    provider   = get_llm_provider()
    print(f"[LLM] Warming up '{model}' ({provider})…")

    messages: list[dict] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": "hi"})

    if provider == "openai":
        # OpenAI-compatible: just fire a minimal request to ensure the model is loaded.
        # No keep_alive or KV-cache priming available — server manages this internally.
        payload = {
            "model":      model,
            "messages":   messages,
            "stream":     False,
            "max_tokens": 1,
        }
        try:
            resp = _HTTP_SESSION.post(f"{url}/v1/chat/completions", json=payload, timeout=180)
            resp.raise_for_status()
            print(f"[LLM] '{model}' ready (OpenAI-compatible server).")
            return True
        except Exception as e:
            print(f"[LLM] Warmup failed (non-fatal): {e}")
            return False

    # ── Ollama ──────────────────────────────────────────────────────────────
    payload = {
        "model":      model,
        "messages":   messages,
        "stream":     False,
        "keep_alive": get_llm_keep_alive(),
        # num_gpu:99 → push ALL transformer layers to GPU (Ollama caps at available)
        # This is safe even without a GPU — Ollama silently ignores if n_gpu_layers=0
        "options":    {"num_predict": 1, "num_gpu": 99},
    }
    try:
        resp = _HTTP_SESSION.post(f"{url}/api/chat", json=payload, timeout=180)
        resp.raise_for_status()
        print(f"[LLM] '{model}' loaded and KV cache primed.")
        return True
    except Exception as e:
        print(f"[LLM] Warmup failed (non-fatal): {e}")
        return False



def _ollama_models(url: str, timeout: int = 4) -> list[str]:
    """Return installed Ollama models with a short-lived cache."""
    key = url.rstrip("/")
    now = time.monotonic()
    cached = _MODEL_CACHE.get(key)
    if cached and now - cached[0] < _MODEL_CACHE_TTL:
        return list(cached[1])
    try:
        resp = _HTTP_SESSION.get(f"{key}/api/tags", timeout=timeout)
        resp.raise_for_status()
        models = [str(item.get("name", "")).strip() for item in resp.json().get("models", []) if item.get("name")]
        _MODEL_CACHE[key] = (now, models)
        return models
    except Exception:
        return list(cached[1]) if cached else []


def resolve_ollama_model(url: str, configured_model: str, log: Callable | None = None) -> str:
    """Choose an installed model, preferring the configured model and then its base name."""
    configured = str(configured_model or "").strip()
    available = _ollama_models(url)
    if not available or not configured:
        return configured
    base = configured.split(":", 1)[0]
    exact = next((name for name in available if name == configured), None)
    if exact:
        return exact
    compatible = next((name for name in available if name == base or name.startswith(base + ":")), None)
    if compatible:
        if log:
            log(f"WRN: modelo local '{configured}' não está instalado; usando '{compatible}'.")
        return compatible
    # Prefer a small installed model when no configured model exists locally.
    preferred = next((name for name in available if any(key in name.lower() for key in ("qwen2.5", "llama3.2", "phi3", "gemma3"))), available[0])
    if log:
        log(f"WRN: modelo local '{configured}' não está instalado; usando '{preferred}'.")
    return preferred


def _ollama_chat_request(
    url: str,
    model: str,
    messages: list[dict],
    *,
    timeout: int,
    stream: bool = False,
    tools: list | None = None,
    num_predict: int = 150,
):
    """POST to Ollama, recovering automatically from stale/missing model selection."""
    active_model = resolve_ollama_model(url, model)
    payload = {
        "model": active_model,
        "messages": messages,
        "stream": stream,
        "keep_alive": get_llm_keep_alive(),
        "options": {"num_predict": num_predict, "num_gpu": 99},
    }
    if tools:
        payload["tools"] = tools
    resp = _HTTP_SESSION.post(f"{url.rstrip('/')}/api/chat", json=payload, timeout=timeout, stream=stream)
    if resp.status_code == 404 and active_model != model:
        resp.close()
        payload["model"] = active_model
        resp = _HTTP_SESSION.post(f"{url.rstrip('/')}/api/chat", json=payload, timeout=timeout, stream=stream)
    return resp, active_model

def check_model_available(log: Callable | None = None) -> bool:
    """
    Returns True if the configured model is already pulled in Ollama.
    Logs an actionable warning (to console + optional UI callback) if not.
    Always returns True for non-Ollama providers (cannot inspect their model list).
    """
    if get_llm_provider() != "ollama":
        return True

    url, model = get_llm_settings()
    try:
        resp = _HTTP_SESSION.get(f"{url}/api/tags", timeout=5)
        resp.raise_for_status()
        pulled = [m.get("name", "") for m in resp.json().get("models", [])]
        model_base = model.split(":")[0]
        found = any(
            m == model or m == model_base or m.startswith(model_base + ":")
            for m in pulled
        )
        if not found:
            available = ", ".join(pulled) if pulled else "none"
            warn = (
                f"WRN: Model '{model}' is not pulled in Ollama.\n"
                f"     Available: {available}\n"
                f"     Fix: ollama pull {model}"
            )
            print(warn)
            if log:
                log(f"WRN: '{model}' not found — run: ollama pull {model}")
        return found
    except Exception:
        return True   # Ollama might still be starting up; non-blocking


def _normalise_llm_base_url(value: object) -> str:
    """Return only the server base URL; callers append /api or /v1 themselves.

    Users commonly paste an endpoint such as ``http://127.0.0.1:11434/api``
    into ``llm_url``. Keeping that suffix would produce ``/api/api/chat`` and
    an opaque 404. The normalizer is deliberately conservative and removes
    only known Ollama/OpenAI endpoint suffixes.
    """
    url = str(value or "").strip().rstrip("/")
    known_suffixes = (
        "/api/chat",
        "/api/generate",
        "/api/tags",
        "/api",
        "/v1/chat/completions",
        "/v1/models",
        "/v1",
    )
    lowered = url.casefold()
    for suffix in known_suffixes:
        if lowered.endswith(suffix):
            url = url[:-len(suffix)].rstrip("/")
            break
    # No Windows "localhost" tenta IPv6 (::1) antes e cada falha custa ~2 s.
    url = re.sub(r"^(https?://)localhost(?=[:/]|$)", r"\g<1>127.0.0.1", url, flags=re.I)
    return url or _DEFAULTS["llm_url"]


_REACHABLE_CACHE: dict[str, tuple[float, bool]] = {}
_REACHABLE_TTL = 30.0


def local_llm_reachable(timeout: float = 0.3) -> bool:
    """O servidor local (Ollama/OpenAI-compatível) aceita conexão? TCP rápido, cacheado 30 s.

    Sem isso cada pedido esperava os timeouts HTTP e o "auto-iniciar" (~12 s) para no fim
    descobrir que o Ollama nem está instalado.
    """
    import socket
    from urllib.parse import urlparse

    url, _ = get_llm_settings()
    now = time.monotonic()
    cached = _REACHABLE_CACHE.get(url)
    if cached and now - cached[0] < _REACHABLE_TTL:
        return cached[1]
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            ok = True
    except OSError:
        ok = False
    _REACHABLE_CACHE[url] = (now, ok)
    return ok


def get_llm_settings() -> tuple[str, str]:
    """Returns (base_url, model_name), normalizing pasted endpoint paths."""
    cfg   = _load_config()
    url   = _normalise_llm_base_url(cfg.get("llm_url", _DEFAULTS["llm_url"]))
    model = str(cfg.get("llm_model", _DEFAULTS["llm_model"]) or _DEFAULTS["llm_model"]).strip()
    return url, model


def get_llm_keep_alive():
    """Return Ollama keep_alive without pinning the model in RAM by default.

    Ollama accepts durations such as ``30s``/``5m``, zero to unload after the
    request, and -1 to keep a model forever. The last option is intentionally
    opt-in because it can consume several gigabytes on weak PCs.
    """
    raw = _load_config().get("llm_keep_alive", _DEFAULTS["llm_keep_alive"])
    if raw is None or raw is False:
        return 0
    if isinstance(raw, (int, float)):
        return int(raw)
    value = str(raw).strip().lower()
    if value in {"", "off", "false", "none", "0"}:
        return 0
    if value == "-1":
        return -1
    if re.fullmatch(r"\d+", value):
        return int(value)
    if re.fullmatch(r"\d+(ms|s|m|h)", value):
        return value
    return _DEFAULTS["llm_keep_alive"]


def llm_health(timeout: float = 2.5) -> dict:
    """Cheap local backend health check used by the UI and recovery logic."""
    provider = get_llm_provider()
    url, configured_model = get_llm_settings()
    started = time.monotonic()
    try:
        if provider == "ollama":
            resp = _HTTP_SESSION.get(f"{url.rstrip('/')}/api/tags", timeout=timeout)
            models = [str(m.get("name", "")) for m in resp.json().get("models", [])] if resp.ok else []
            active = resolve_ollama_model(url, configured_model) if resp.ok else configured_model
            return {
                "ok": resp.ok, "provider": provider, "url": url,
                "configured_model": configured_model, "active_model": active,
                "models": models[:12],
                "latency_ms": round((time.monotonic() - started) * 1000, 1),
            }
        resp = _HTTP_SESSION.get(f"{url.rstrip('/')}/v1/models", timeout=timeout)
        return {
            "ok": resp.ok, "provider": provider, "url": url,
            "configured_model": configured_model,
            "latency_ms": round((time.monotonic() - started) * 1000, 1),
        }
    except Exception as exc:
        return {
            "ok": False, "provider": provider, "url": url,
            "configured_model": configured_model,
            "error": type(exc).__name__,
            "message": str(exc)[:300],
            "latency_ms": round((time.monotonic() - started) * 1000, 1),
        }


def call_llm(
    messages: list,
    tools:    list | None = None,
    timeout:  int = 120,
    max_tokens: int = 150,
) -> dict:
    """
    Non-streaming chat request.  Routes to Ollama or OpenAI-compatible backend.

    Returns:
        {"content": str, "tool_calls": list}
    """
    url, model = get_llm_settings()
    provider   = get_llm_provider()

    if provider == "openai":
        endpoint = f"{url}/v1/chat/completions"
        payload: dict = {
            "model":      model,
            "messages":   messages,
            "stream":     False,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"]       = tools
            payload["tool_choice"] = "auto"
        try:
            resp = _HTTP_SESSION.post(endpoint, json=payload, timeout=timeout)
            resp.raise_for_status()
            choice = resp.json().get("choices", [{}])[0]
            msg    = choice.get("message", {})
            # OpenAI tool_calls format → normalise to Ollama-style
            raw_tc  = msg.get("tool_calls") or []
            tc_list = [
                {
                    "id":       t.get("id", ""),
                    "function": {
                        "name":      t["function"]["name"],
                        "arguments": (
                            json.loads(t["function"]["arguments"])
                            if isinstance(t["function"].get("arguments"), str)
                            else t["function"].get("arguments", {})
                        ),
                    },
                }
                for t in raw_tc
            ]
            return {
                "content":    (msg.get("content") or "").strip(),
                "tool_calls": tc_list,
            }
        except Exception as e:
            raise RuntimeError(f"OpenAI-compatible LLM call failed: {e}")

    # ── Ollama ──────────────────────────────────────────────────────────────
    try:
        resp, _active_model = _ollama_chat_request(
            url, model, messages, timeout=timeout, stream=False, tools=tools, num_predict=max_tokens
        )
        resp.raise_for_status()
        data = resp.json()
        msg  = data.get("message", {})
        return {
            "content":    (msg.get("content") or "").strip(),
            "tool_calls": msg.get("tool_calls") or [],
        }
    except requests.exceptions.ConnectionError as e:
        print(f"[LLM] ConnectionError — trying to restart Ollama… ({e})")
        if ensure_ollama_running():
            try:
                retry_resp, _active_model = _ollama_chat_request(
                    url, model, messages, timeout=timeout, stream=False, tools=tools, num_predict=max_tokens
                )
                retry_resp.raise_for_status()
                data = retry_resp.json()
                msg = data.get("message", {})
                return {
                    "content": (msg.get("content") or "").strip(),
                    "tool_calls": msg.get("tool_calls") or [],
                }
            except Exception:
                pass
        raise RuntimeError(
            f"Cannot connect to Ollama at {url}. "
            "Make sure Ollama is installed and run: ollama serve"
        )
    except requests.exceptions.Timeout:
        raise RuntimeError("Ollama request timed out after 120 s.")
    except requests.exceptions.HTTPError as e:
        print(f"[LLM] HTTPError: {e.response.status_code} — {e.response.text[:200]}")
        raise RuntimeError(f"Ollama HTTP error: {e.response.status_code}")
    except Exception as e:
        print(f"[LLM] Unexpected error: {type(e).__name__}: {e}")
        raise RuntimeError(f"LLM call failed: {e}")


def call_llm_text(
    prompt:  str,
    system:  str | None = None,
    model:   str | None = None,
    timeout: int = 75,
) -> str:
    """
    Simple text-only generation (no tools).
    Used by planner, executor, error_handler, code_helper, dev_agent.
    """
    started = time.monotonic()
    url, default_model = get_llm_settings()
    provider = get_llm_provider()
    m        = model or default_model

    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    if provider == "openai":
        payload = {"model": m, "messages": messages, "stream": False, "max_tokens": 384}
        try:
            resp = _HTTP_SESSION.post(f"{url}/v1/chat/completions", json=payload, timeout=timeout)
            resp.raise_for_status()
            choices = resp.json().get("choices", [])
            result = (choices[0].get("message", {}).get("content") or "").strip() if choices else ""
            print(f"[LLM] local text {provider}/{m} {((time.monotonic()-started)*1000):.0f}ms")
            return result
        except Exception as exc:
            raise RuntimeError(f"OpenAI-compatible local LLM call failed: {exc}")

    try:
        resp, _active_model = _ollama_chat_request(
            url, m, messages, timeout=timeout, stream=False, num_predict=384
        )
        resp.raise_for_status()
        result = (resp.json().get("message", {}).get("content") or "").strip()
        print(f"[LLM] local text {provider}/{m} {((time.monotonic()-started)*1000):.0f}ms")
        return result
    except requests.exceptions.ConnectionError:
        if ensure_ollama_running():
            try:
                retry_resp, _active_model = _ollama_chat_request(
                    url, m, messages, timeout=timeout, stream=False, num_predict=384
                )
                retry_resp.raise_for_status()
                return (retry_resp.json().get("message", {}).get("content") or "").strip()
            except Exception:
                pass
        raise RuntimeError(
            f"Não foi possível conectar ao Ollama em {url}. "
            "Instale/inicie o Ollama e use: ollama serve"
        )
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "desconhecido"
        if status == 404:
            available = _ollama_models(url)
            if available:
                chosen = resolve_ollama_model(url, m)
                raise RuntimeError(
                    f"Modelo local '{m}' não foi encontrado no Ollama. "
                    f"Modelos disponíveis: {', '.join(available[:6])}. "
                    f"O Rafael tentou usar '{chosen}'."
                ) from exc
            raise RuntimeError(
                "O servidor local respondeu 404 porque nenhum modelo compatível está disponível. "
                f"Instale um modelo com: ollama pull {m} (HTTP 404)."
            ) from exc
        raise RuntimeError(f"O servidor local retornou HTTP {status}.") from exc
    except Exception as e:
        raise RuntimeError(f"Falha na chamada textual local: {e}")


def _stream_openai(
    messages: list,
    tools:    list | None,
    timeout:  int,
) -> Generator[dict, None, None]:
    """
    Streaming backend for OpenAI-compatible servers (LM Studio, LocalAI, Jan…).

    Parses Server-Sent Events (SSE) and accumulates streaming tool-call fragments
    so the output format is identical to the Ollama backend.
    """
    url, model = get_llm_settings()
    endpoint   = f"{url}/v1/chat/completions"

    payload: dict = {
        "model":      model,
        "messages":   messages,
        "stream":     True,
        "max_tokens": 150,
    }
    if tools:
        payload["tools"]       = tools
        payload["tool_choice"] = "auto"

    try:
        with _HTTP_SESSION.post(endpoint, json=payload, timeout=timeout, stream=True) as resp:
            resp.raise_for_status()
            full_content = ""
            buf          = ""
            # tool_call fragments: index → {"id", "function": {"name", "arguments"}}
            tc_fragments: dict[int, dict] = {}

            for raw in resp.iter_lines():
                if not raw:
                    continue
                # SSE lines look like: b"data: {...}" or b"data: [DONE]"
                line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue

                choice = chunk.get("choices", [{}])[0]
                delta  = choice.get("delta", {})
                text   = delta.get("content") or ""

                full_content += text
                buf          += text
                if text:
                    yield {"type": "chunk", "text": text}

                # Accumulate sentence boundaries for streaming TTS
                while True:
                    m = _SENT_END.search(buf)
                    if not m:
                        break
                    sentence = buf[: m.start() + 1].strip()
                    buf      = buf[m.end():]
                    if sentence:
                        yield {"type": "sentence", "text": sentence}

                # Accumulate streaming tool-call fragments
                for tc in (delta.get("tool_calls") or []):
                    idx = tc.get("index", 0)
                    if idx not in tc_fragments:
                        tc_fragments[idx] = {"id": "", "function": {"name": "", "arguments": ""}}
                    frag = tc_fragments[idx]
                    frag["id"] = frag["id"] or tc.get("id", "")
                    fn = tc.get("function", {})
                    frag["function"]["name"]      += fn.get("name") or ""
                    frag["function"]["arguments"] += fn.get("arguments") or ""

                finish = choice.get("finish_reason")
                if finish in ("stop", "tool_calls", "length"):
                    break

            # Flush any trailing content
            if buf.strip():
                yield {"type": "sentence", "text": buf.strip()}

            # Parse accumulated tool-call argument strings → dicts
            tool_calls: list = []
            for idx in sorted(tc_fragments):
                frag = tc_fragments[idx]
                args = frag["function"]["arguments"]
                try:
                    args = json.loads(args)
                except Exception:
                    pass   # leave as raw string; _execute_tool handles it
                tool_calls.append({
                    "id":       frag["id"],
                    "function": {"name": frag["function"]["name"], "arguments": args},
                })

            yield {
                "type":       "done",
                "content":    full_content.strip(),
                "tool_calls": tool_calls,
            }

    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            f"Cannot reach OpenAI-compatible server at {url}.\n"
            "Make sure LM Studio / LocalAI / Jan is running and the server is started."
        )
    except requests.exceptions.Timeout:
        raise RuntimeError("OpenAI-compatible stream timed out.")
    except requests.exceptions.HTTPError as e:
        raise RuntimeError(f"OpenAI-compatible HTTP error: {e.response.status_code}")
    except Exception as e:
        raise RuntimeError(f"OpenAI-compatible stream failed: {e}")


def call_llm_stream(
    messages: list,
    tools:    list | None = None,
    timeout:  int = 120,
) -> Generator[dict, None, None]:
    """
    Streaming chat request.  Routes to Ollama or OpenAI-compatible backend.

    Yields:
        {"type": "sentence", "text": str}   — each complete sentence as it arrives
        {"type": "done", "content": str, "tool_calls": list}  — when stream ends

    Sentences are split on [.!?] + whitespace so TTS can start immediately.
    Tool calls always appear in the final "done" event.
    """
    provider = get_llm_provider()
    if provider == "openai":
        yield from _stream_openai(messages, tools, timeout)
        return

    url, model = get_llm_settings()
    endpoint   = f"{url}/api/chat"

    payload: dict = {
        "model":      model,
        "messages":   messages,
        "stream":     True,
        "keep_alive": get_llm_keep_alive(),
        # 150 tokens ≈ 100 words ≈ 3-4 sentences — enough for any voice reply.
        # num_gpu:99 pushes all layers to GPU; num_thread removed (Ollama auto-tunes).
        "options":    {"num_predict": 150, "num_gpu": 99},
    }
    if tools:
        payload["tools"] = tools

    def _do_stream() -> Generator[dict, None, None]:
        with _HTTP_SESSION.post(endpoint, json=payload, timeout=timeout, stream=True) as resp:
            resp.raise_for_status()
            full_content = ""
            tool_calls:  list = []
            buf          = ""

            for raw in resp.iter_lines():
                if not raw:
                    continue
                try:
                    chunk = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                msg   = chunk.get("message", {})
                delta = msg.get("content") or ""

                full_content += delta
                buf          += delta
                if delta:
                    yield {"type": "chunk", "text": delta}

                # Yield complete sentences as they accumulate
                while True:
                    m = _SENT_END.search(buf)
                    if not m:
                        break
                    sentence = buf[: m.start() + 1].strip()
                    buf      = buf[m.end() :]
                    if sentence:
                        yield {"type": "sentence", "text": sentence}

                tc = msg.get("tool_calls")
                if tc:
                    tool_calls.extend(tc)

                if chunk.get("done"):
                    if buf.strip():
                        yield {"type": "sentence", "text": buf.strip()}

                    yield {
                        "type":       "done",
                        "content":    full_content.strip(),
                        "tool_calls": tool_calls,
                    }
                    return

    try:
        yield from _do_stream()
    except requests.exceptions.ConnectionError as e:
        print(f"[LLM] Stream ConnectionError — trying to restart Ollama… ({e})")
        if ensure_ollama_running():
            yield from _do_stream()
            return
        raise RuntimeError(
            f"Cannot connect to Ollama at {url}. "
            "Make sure Ollama is installed and run: ollama serve"
        )
    except requests.exceptions.Timeout:
        raise RuntimeError("Ollama stream timed out.")
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else "desconhecido"
        if status == 404:
            available = _ollama_models(url)
            detail = f" Modelos disponíveis: {', '.join(available[:6])}." if available else " Nenhum modelo local foi localizado."
            raise RuntimeError(f"O Ollama não encontrou o modelo configurado.{detail}") from e
        raise RuntimeError(f"Ollama HTTP error: {status}") from e
    except Exception as e:
        print(f"[LLM] Stream error: {type(e).__name__}: {e}")
        raise RuntimeError(f"LLM stream failed: {e}")
