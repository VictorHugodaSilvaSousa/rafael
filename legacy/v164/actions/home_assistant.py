"""Optional local Home Assistant/MQTT bridge.

The bridge is deliberately disabled until the user configures and enables it.
Only presence, media volume and phone-call events are accepted. It never
unlocks Windows, executes arbitrary commands, or accepts wildcard topics.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import threading
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import requests

try:
    import paho.mqtt.client as mqtt  # type: ignore
except Exception:  # optional dependency
    mqtt = None

from memory.config_manager import CONFIG_FILE, load_api_keys

_ALLOWED_EVENTS = {"presence", "call", "volume", "media"}
_ALLOWED_DOMAINS = {"light", "switch", "input_boolean", "media_player", "homeassistant"}
_ALLOWED_SERVICES = {"turn_on", "turn_off", "toggle", "volume_set"}
_DEFAULT_TOPIC = "homeassistant/rafael/event"


class HomeAssistantBridge:
    def __init__(self, on_event: Callable[[dict], None] | None = None):
        self.on_event = on_event
        self._client = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def status(self) -> dict:
        cfg = load_api_keys().get("mqtt", {})
        return {
            "enabled": bool(cfg.get("enabled", False)),
            "configured": bool(cfg.get("host")),
            "host": str(cfg.get("host", "")),
            "port": int(cfg.get("port", 1883)),
            "topic": str(cfg.get("topic", _DEFAULT_TOPIC)),
            "dependency_installed": mqtt is not None,
            "running": self._client is not None,
            "accepted_events": sorted(_ALLOWED_EVENTS),
            "security": "MQTT não pode destrancar o Windows nem executar comandos arbitrários.",
        }

    def start(self) -> dict:
        cfg = load_api_keys().get("mqtt", {})
        if not cfg.get("enabled", False):
            return {"ok": False, "message": "MQTT está desativado. Configure e habilite explicitamente primeiro."}
        if mqtt is None:
            return {"ok": False, "message": "Dependência opcional paho-mqtt não instalada."}
        if not cfg.get("host"):
            return {"ok": False, "message": "Broker MQTT não configurado."}
        if self._client is not None:
            return {"ok": True, "message": "Ponte MQTT já está ativa."}

        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="rafael-local")
        except (AttributeError, TypeError):
            # Compatibility with paho-mqtt 1.x, which has no CallbackAPIVersion.
            client = mqtt.Client(client_id="rafael-local")
        username = str(cfg.get("username", ""))
        password = str(cfg.get("password", ""))
        if username:
            client.username_pw_set(username, password)
        client.on_message = self._on_message
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        self._client = client
        self._stop.clear()
        try:
            client.connect(str(cfg["host"]), int(cfg.get("port", 1883)), keepalive=30)
            self._thread = threading.Thread(target=client.loop_forever, kwargs={"retry_first_connection": True}, daemon=True)
            self._thread.start()
            return {"ok": True, "message": "Ponte MQTT iniciada com inscrição somente no tópico configurado."}
        except Exception as exc:
            self._client = None
            return {"ok": False, "message": f"Falha ao conectar ao broker MQTT: {exc}"}

    def stop(self) -> dict:
        if self._client is None:
            return {"ok": True, "message": "Ponte MQTT já estava parada."}
        client, self._client = self._client, None
        self._stop.set()
        try:
            client.disconnect()
        except Exception:
            pass
        thread = self._thread
        self._thread = None
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2)
        return {"ok": True, "message": "Ponte MQTT parada."}

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if int(reason_code) == 0:
            cfg = load_api_keys().get("mqtt", {})
            client.subscribe(str(cfg.get("topic", _DEFAULT_TOPIC)), qos=1)

    def _on_disconnect(self, client, userdata, *args):
        return None

    def _on_message(self, client, userdata, message):
        try:
            payload = json.loads(message.payload.decode("utf-8"))
            event = str(payload.get("event", "")).lower().strip()
            if event not in _ALLOWED_EVENTS:
                return
            safe = {"event": event}
            for key in ("present", "contact", "caller", "volume", "playing"):
                if key in payload:
                    safe[key] = payload[key]
            if self.on_event:
                self.on_event(safe)
        except Exception:
            return


_bridge = HomeAssistantBridge()


def _is_private_local_host(hostname: str) -> bool:
    host = (hostname or "").strip().lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        try:
            resolved = socket.gethostbyname(host)
            return ipaddress.ip_address(resolved).is_private
        except (OSError, ValueError):
            return False


def home_assistant_http(domain: str, service: str, entity_id: str = "", value: float | None = None,
                        confirmed: bool = False) -> dict:
    """Call one allowlisted Home Assistant service over a private local URL."""
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de alterar um dispositivo da casa."}
    cfg = load_api_keys().get("home_assistant_http", {})
    base_url = str(cfg.get("url", "")).strip().rstrip("/")
    token = str(cfg.get("token", "")).strip()
    parsed = urlparse(base_url)
    if parsed.scheme != "http" or not _is_private_local_host(parsed.hostname or ""):
        return {"ok": False, "message": "O Home Assistant HTTP deve usar URL http local/privada; HTTPS remoto ou host público foi bloqueado."}
    domain = str(domain or "").strip().lower()
    service = str(service or "").strip().lower()
    if domain not in _ALLOWED_DOMAINS or service not in _ALLOWED_SERVICES:
        return {"ok": False, "message": "Domínio ou serviço não permitido pela allowlist local."}
    if not token:
        return {"ok": False, "message": "Configure o token local do Home Assistant."}
    payload: dict[str, object] = {}
    if entity_id:
        payload["entity_id"] = entity_id.strip()
    if service == "volume_set":
        if value is None or not 0 <= float(value) <= 1:
            return {"ok": False, "message": "volume_set exige value entre 0 e 1."}
        payload["volume_level"] = float(value)
    try:
        response = requests.post(f"{base_url}/api/services/{domain}/{service}", json=payload,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                                 timeout=5)
        return {"ok": response.ok, "status_code": response.status_code, "domain": domain, "service": service,
                "entity_id": entity_id, "message": "Serviço local enviado." if response.ok else response.text[:200]}
    except requests.RequestException as exc:
        return {"ok": False, "message": f"Falha controlada na chamada local: {exc}"}


def home_assistant_action(action: str, confirmed: bool = False, **kwargs) -> dict:
    """Handle MQTT status/start/stop and allowlisted local HTTP device controls."""
    action = str(action or "status").lower().strip()
    if action == "status":
        return _bridge.status()
    if action == "start":
        if not confirmed:
            return {"ok": False, "message": "Confirme explicitamente antes de iniciar a ponte MQTT."}
        return _bridge.start()
    if action == "stop":
        return _bridge.stop()
    if action in {"http", "device", "control"}:
        return home_assistant_http(kwargs.get("domain", ""), kwargs.get("service", ""), kwargs.get("entity_id", ""), kwargs.get("value"), confirmed)
    return {"ok": False, "message": "Ação inválida. Use status, start, stop ou http."}


def set_event_callback(callback: Callable[[dict], None] | None) -> None:
    _bridge.on_event = callback


def config_path() -> Path:
    return CONFIG_FILE


__all__ = ["home_assistant_action", "home_assistant_http", "set_event_callback"]

