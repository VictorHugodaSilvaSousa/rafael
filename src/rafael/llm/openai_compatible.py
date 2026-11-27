"""Provider compatível com a API de chat da OpenAI (``POST {base}/chat/completions``).

Funciona com o Ollama (``http://127.0.0.1:11434/v1``) e com qualquer serviço compatível.

Regras de segurança e robustez:
- A chave (se houver) vai só no cabeçalho ``Authorization``; nunca em URL nem em log.
- URL fora do loopback exige HTTPS: nada de texto puro pela rede.
- Timeout por requisição; retry limitado (padrão 2) com backoff, só para falhas
  transitórias (conexão, timeout, 429, 5xx). Outros 4xx falham na hora.
- Resposta limitada em tamanho e número de tool calls.
- Erros viram ``ExternalServiceError`` com detalhe sanitizado (status, tipo), sem o corpo
  da resposta, que pode ecoar o prompt.
- A saída do modelo é **não confiável**: argumentos JSON inválidos não quebram nada. Viram
  um pedido que o executor rejeita na validação de schema.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

import httpx2 as httpx
from pydantic import SecretStr

from rafael.config.settings import is_loopback
from rafael.core.errors import ConfigError, ExternalServiceError
from rafael.core.logging import get_logger
from rafael.llm.base import ChatMessage, LLMResponse, ToolCallRequest
from rafael.tools.schemas import ToolSpec

log = get_logger(__name__)

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_TOOL_CALLS = 8
INVALID_ARGUMENTS_MARKER = "_invalid_arguments"
_RETRY_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504})

Sleep = Callable[[float], Awaitable[None]]


def validate_base_url(base_url: str) -> str:
    parts = urlsplit(base_url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError("RAFAEL_LLM_BASE_URL inválida",
                          public_message="RAFAEL_LLM_BASE_URL precisa ser http(s)://host[:porta]/...")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ConfigError("credenciais/query na URL do LLM",
                          public_message="Não coloque credenciais nem parâmetros na URL do LLM; "
                          "use RAFAEL_LLM_API_KEY.")
    if parts.scheme == "http" and not is_loopback(parts.hostname):
        raise ConfigError("LLM remoto sem TLS",
                          public_message="Provider fora desta máquina exige https://.")
    return base_url.rstrip("/")


def _to_wire(message: ChatMessage) -> dict[str, Any]:
    wire: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.role == "assistant" and message.tool_calls:
        wire["tool_calls"] = [
            {"id": call.id, "type": "function",
             "function": {"name": call.name,
                          "arguments": json.dumps(call.arguments, ensure_ascii=False)}}
            for call in message.tool_calls
        ]
    if message.role == "tool":
        wire["tool_call_id"] = message.tool_call_id
    return wire


def _tool_wire(spec: ToolSpec) -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": spec.name, "description": spec.description, "parameters": spec.input_schema,
    }}


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            return {INVALID_ARGUMENTS_MARKER: True}
        if isinstance(parsed, dict):
            return parsed
    return {INVALID_ARGUMENTS_MARKER: True}


def parse_completion(payload: Any) -> LLMResponse:
    try:
        message = payload["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise ExternalServiceError("resposta sem choices[0].message",
                                   public_message="O modelo devolveu uma resposta inválida.") \
            from None
    text = message.get("content") or ""
    if not isinstance(text, str):
        text = ""
    calls: list[ToolCallRequest] = []
    for index, raw in enumerate((message.get("tool_calls") or [])[:MAX_TOOL_CALLS]):
        function = raw.get("function") if isinstance(raw, dict) else None
        if not isinstance(function, dict) or not isinstance(function.get("name"), str):
            continue
        calls.append(ToolCallRequest(
            id=str(raw.get("id") or f"call_{index}")[:128],
            name=function["name"][:64],
            arguments=_parse_arguments(function.get("arguments")),
        ))
    return LLMResponse(text=text, tool_calls=tuple(calls))


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: SecretStr | None = None,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        temperature: float = 0.3,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if not model:
            raise ConfigError("modelo não configurado",
                              public_message="Defina RAFAEL_LLM_MODEL (ex.: qwen2.5:7b).")
        self.base_url = validate_base_url(base_url)
        self.model = model
        self.name = f"openai_compatible:{model}"
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_retries = max(0, min(max_retries, 5))
        self._temperature = temperature
        self._transport = transport
        self._sleep = sleep

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key is not None and self._api_key.get_secret_value():
            headers["Authorization"] = f"Bearer {self._api_key.get_secret_value()}"
        return headers

    async def complete(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [_to_wire(m) for m in messages],
            "temperature": self._temperature,
            "stream": False,
        }
        if tools:
            body["tools"] = [_tool_wire(spec) for spec in tools]
        payload = await self._post_with_retry("/chat/completions", body)
        return parse_completion(payload)

    async def _post_with_retry(self, path: str, body: dict[str, Any]) -> Any:
        attempt = 0
        while True:
            try:
                return await self._post_once(path, body)
            except _Retryable as exc:
                if attempt >= self._max_retries:
                    raise ExternalServiceError(
                        f"{self.name}: {exc.reason} após {attempt + 1} tentativa(s)",
                        public_message=exc.public_message,
                    ) from None
                delay = min(exc.retry_after or 0.5 * (2**attempt), 10.0)
                log.warning("llm_retry", provider=self.name, reason=exc.reason,
                            attempt=attempt + 1, delay_s=delay)
                attempt += 1
                await self._sleep(delay)

    async def _post_once(self, path: str, body: dict[str, Any]) -> Any:
        timeout = httpx.Timeout(self._timeout, connect=min(5.0, self._timeout))
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=timeout,
                                         transport=self._transport,
                                         follow_redirects=False) as client:
                response = await client.post(path, json=body, headers=self._headers())
        except httpx.TimeoutException:
            raise _Retryable("timeout", "O modelo de linguagem não respondeu a tempo.") from None
        except httpx.HTTPError as exc:
            raise _Retryable(type(exc).__name__,
                             "Não foi possível conectar ao modelo de linguagem. "
                             "Ele está rodando (ex.: Ollama aberto)?") from None

        if response.status_code in _RETRY_STATUS:
            raise _Retryable(f"HTTP {response.status_code}",
                             "O modelo de linguagem está indisponível no momento.",
                             _retry_after(response))
        if response.status_code >= 400:
            message = {401: "Chave do provider recusada (RAFAEL_LLM_API_KEY).",
                       403: "Acesso negado pelo provider.",
                       404: "Modelo ou endpoint não encontrado. Confira RAFAEL_LLM_MODEL "
                            "(no Ollama: 'ollama pull <modelo>')."}.get(
                response.status_code, "O provider recusou a requisição.")
            raise ExternalServiceError(f"{self.name}: HTTP {response.status_code}",
                                       public_message=message)
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise ExternalServiceError(
                f"{self.name}: resposta grande demais",
                public_message="O modelo devolveu uma resposta grande demais.",
            )
        try:
            return response.json()
        except ValueError:
            raise ExternalServiceError(f"{self.name}: resposta não é JSON",
                                       public_message="O modelo devolveu uma resposta inválida.") \
                from None


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


class _Retryable(Exception):
    """Sinal interno: falha transitória que pode ser repetida."""

    def __init__(self, reason: str, public_message: str, retry_after: float | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.public_message = public_message
        self.retry_after = retry_after
