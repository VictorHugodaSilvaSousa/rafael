"""Ponte Android–PC do Rafael, limitada à rede privada e iniciada manualmente.

O módulo não é iniciado na abertura do Rafael. Ele só atende depois de uma
confirmação explícita, em um IPv4 privado indicado pelo usuário, e expõe apenas
status e consultas locais sem efeito mutável.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import os
import secrets
import socket
import threading
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


_STATE_FILE = Path.home() / ".rafael_state" / "mobile_companion.json"
_LOCK = threading.RLock()
_SERVER: ThreadingHTTPServer | None = None
_SERVER_THREAD: threading.Thread | None = None
_BIND_ENDPOINT = ""
_TOKEN = ""

_SAFE_COMMANDS = {
    "visao geral": "overview",
    "visão geral": "overview",
    "status": "overview",
    "desempenho": "performance",
    "performance": "performance",
    "rede": "network",
    "network": "network",
    "alertas": "alerts",
    "alerts": "alerts",
    "privacidade": "privacy",
    "privacy": "privacy",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_state() -> dict[str, Any]:
    try:
        data = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(data: dict[str, Any]) -> None:
    _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = _STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, _STATE_FILE)
    try:
        os.chmod(_STATE_FILE, 0o600)
    except OSError:
        pass


def _validate_private_host(host: str) -> str:
    candidate = str(host or "").strip()
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError("Informe o IPv4 privado do PC, por exemplo 192.168.1.20.") from exc
    if address.version != 4 or address.is_loopback or address.is_unspecified or not address.is_private:
        raise ValueError("A ponte móvel aceita somente um IPv4 privado da rede Wi‑Fi; localhost e IP público são bloqueados.")
    return candidate


def _validate_port(port: int | str) -> int:
    try:
        value = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError("A porta deve ser numérica.") from exc
    if not 1024 <= value <= 65535:
        raise ValueError("A porta deve ficar entre 1024 e 65535.")
    return value


def _public_status() -> dict[str, Any]:
    stored = _read_state()
    return {
        "ok": True,
        "active": _SERVER is not None,
        "endpoint": _BIND_ENDPOINT if _SERVER is not None else "",
        "pairing_ready": bool(stored.get("token")),
        "pc_name": socket.gethostname(),
        "capabilities": ["overview", "performance", "network", "alerts", "privacy"],
        "privacy": "A ponte fica desligada por padrão, aceita somente rede privada e não oferece ações mutáveis.",
    }


def _prepare_pairing() -> dict[str, Any]:
    token = secrets.token_urlsafe(32).replace("-", "_")
    stored = _read_state()
    stored["token"] = token
    stored["created_at"] = _now()
    _write_state(stored)
    return {
        "ok": True,
        "pairing_code": token,
        "message": "Código local criado. Inicie a ponte local para exibir o QR no Rafael e pareie o celular pela câmera.",
        "expires": "O código permanece válido até ser revogado ou substituído por outro código local.",
    }


def suggested_private_host() -> str:
    """Retorna um IPv4 privado local para preencher a interface, sem iniciar rede."""
    try:
        candidates = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return ""
    for candidate in candidates:
        host = str(candidate[4][0])
        try:
            return _validate_private_host(host)
        except ValueError:
            continue
    return ""


def _pairing_payload() -> dict[str, Any]:
    """Monta o QR somente quando a ponte privada já está ativa."""
    stored = _read_state()
    token = str(stored.get("token") or "")
    if _SERVER is None or not _BIND_ENDPOINT or len(token) < 24:
        return {
            "ok": False,
            "message": "Inicie a ponte móvel local antes de exibir um QR de pareamento.",
        }
    return {
        "ok": True,
        "payload": {
            "endpoint": _BIND_ENDPOINT,
            "deviceName": socket.gethostname(),
            "token": token,
        },
        "message": "QR de pareamento pronto. Ele contém um token local revogável.",
    }


def _test_pairing_bridge() -> dict[str, Any]:
    """Testa localmente a rota autenticada da ponte, sem depender do telefone."""
    payload = _pairing_payload()
    if not payload.get("ok"):
        return payload

    qr_data = payload["payload"]
    endpoint = urlsplit(str(qr_data["endpoint"]))
    connection: HTTPConnection | None = None
    try:
        connection = HTTPConnection(endpoint.hostname, endpoint.port, timeout=2.0)
        connection.request("GET", "/v1/status", headers={"X-Rafael-Token": str(qr_data["token"])})
        response = connection.getresponse()
        body = response.read(2048).decode("utf-8")
        parsed = json.loads(body) if body else {}
        if response.status != HTTPStatus.OK or not isinstance(parsed, dict) or not parsed.get("connected"):
            return {"ok": False, "message": "A ponte respondeu, mas recusou o teste de pareamento local."}
    except (OSError, ValueError, HTTPException, json.JSONDecodeError):
        return {"ok": False, "message": "Não foi possível validar a ponte local neste PC."}
    finally:
        if connection is not None:
            connection.close()
    return {
        "ok": True,
        "message": "Ponte e token validados no PC. Agora leia o QR no Rafael Mobile e use o teste de conexão no celular.",
    }


def _run_safe_command(command: str) -> dict[str, Any]:
    normalized = " ".join(str(command or "").lower().strip().split())
    action = _SAFE_COMMANDS.get(normalized)
    if not action:
        return {
            "accepted": False,
            "message": "O celular pode solicitar somente visão geral, desempenho, rede, alertas ou privacidade.",
        }
    try:
        from actions.local_operations_center import local_operations_center

        result = local_operations_center(action=action)
        return {"accepted": True, "message": "Consulta local concluída.", "result": result}
    except Exception:
        return {"accepted": False, "message": "Não foi possível concluir a consulta local agora."}


def _handler_for(token: str):
    class RafaelMobileHandler(BaseHTTPRequestHandler):
        server_version = "RafaelMobileBridge/1.0"

        def log_message(self, _format: str, *_args: Any) -> None:
            return

        def _authorized(self) -> bool:
            supplied = self.headers.get("X-Rafael-Token", "")
            return bool(supplied) and hmac.compare_digest(supplied, token)

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/v1/status":
                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Rota não encontrada."})
                return
            if not self._authorized():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"message": "Pareamento inválido."})
                return
            status = _public_status()
            self._send_json(HTTPStatus.OK, {
                "connected": True,
                "pcName": status["pc_name"],
                "message": "Rafael no PC conectado pela rede local.",
                "capabilities": status["capabilities"],
            })

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/v1/command":
                self._send_json(HTTPStatus.NOT_FOUND, {"message": "Rota não encontrada."})
                return
            if not self._authorized():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"message": "Pareamento inválido."})
                return
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                if not 0 < content_length <= 512:
                    raise ValueError
                payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
                command = payload.get("command") if isinstance(payload, dict) else ""
                if not isinstance(command, str) or len(command.strip()) > 320:
                    raise ValueError
            except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"accepted": False, "message": "Comando inválido."})
                return
            result = _run_safe_command(command)
            self._send_json(HTTPStatus.OK, result)

    return RafaelMobileHandler


def _start(host: str, port: int) -> dict[str, Any]:
    global _SERVER, _SERVER_THREAD, _BIND_ENDPOINT, _TOKEN
    private_host = _validate_private_host(host)
    private_port = _validate_port(port)
    stored = _read_state()
    token = str(stored.get("token") or "")
    if len(token) < 24:
        return {"ok": False, "message": "Crie um código de pareamento antes de iniciar a ponte móvel."}
    if _SERVER is not None:
        return {"ok": True, "message": "A ponte móvel já está ativa.", **_public_status()}
    try:
        server = ThreadingHTTPServer((private_host, private_port), _handler_for(token))
        server.daemon_threads = True
        worker = threading.Thread(target=server.serve_forever, name="rafael-mobile-bridge", daemon=True)
        worker.start()
    except OSError as exc:
        return {"ok": False, "message": f"Não foi possível iniciar a ponte local: {exc}"}
    _SERVER, _SERVER_THREAD, _TOKEN = server, worker, token
    _BIND_ENDPOINT = f"http://{private_host}:{private_port}"
    return {"ok": True, "message": "Ponte móvel iniciada somente na rede local.", **_public_status()}


def _stop() -> dict[str, Any]:
    global _SERVER, _SERVER_THREAD, _BIND_ENDPOINT, _TOKEN
    if _SERVER is not None:
        _SERVER.shutdown()
        _SERVER.server_close()
    if _SERVER_THREAD is not None:
        _SERVER_THREAD.join(timeout=2)
    _SERVER = _SERVER_THREAD = None
    _BIND_ENDPOINT = ""
    _TOKEN = ""
    return {"ok": True, "message": "Ponte móvel interrompida."}


def mobile_companion(
    action: str = "status",
    confirmed: bool = False,
    host: str = "",
    port: int = 8791,
) -> dict[str, Any]:
    """Controla explicitamente a ponte móvel local do Rafael."""
    choice = str(action or "status").lower().strip()
    with _LOCK:
        if choice == "status":
            return _public_status()
        if choice in {"prepare", "prepare_pairing"}:
            if not confirmed:
                return {"ok": False, "message": "Confirme para criar um código de pareamento local."}
            return _prepare_pairing()
        if choice in {"qr", "pairing_qr"}:
            return _pairing_payload()
        if choice in {"test", "test_pairing"}:
            return _test_pairing_bridge()
        if choice == "start":
            if not confirmed:
                return {"ok": False, "message": "Confirme para iniciar a ponte móvel na rede local."}
            return _start(host, port)
        if choice == "stop":
            if not confirmed:
                return {"ok": False, "message": "Confirme para interromper a ponte móvel."}
            return _stop()
        if choice == "revoke":
            if not confirmed:
                return {"ok": False, "message": "Confirme para revogar o pareamento de todos os celulares."}
            _stop()
            try:
                _STATE_FILE.unlink(missing_ok=True)
            except OSError:
                pass
            return {"ok": True, "message": "Pareamento móvel revogado e ponte interrompida."}
    return {"ok": False, "message": "Ação inválida. Use status, prepare, start, qr, test, stop ou revoke."}
