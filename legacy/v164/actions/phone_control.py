"""Ferramenta phone_control: o Rafael age no celular Android (abrir apps, links, discador, alarme, mídia, volume) pelo ADB."""
from __future__ import annotations

from typing import Any

from core import phone


def phone_control(parameters: dict[str, Any] | None = None, player: Any = None, device: phone.Phone | None = None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "status").strip().lower()
    result = phone.run_action(device or phone.Phone(), action, p)
    if player is not None and hasattr(player, "write_log"):
        player.write_log(f"[celular] {action}: {str(result.get('message', ''))[:120]}")
    result["instruction"] = "Diga em uma frase o que aconteceu no celular. Só diga que abriu se message disser 'confirmado'."
    return result


DECLARATION = {
    "name": "phone_control",
    "description": "Age no celular Android conectado ao PC (adb): devices, status (bateria, tela), open_app (app = nome ou pacote; confirma se abriu), "
                   "find_app, open_url (url), dial (number: só abre o discador), sms (number, text: só abre o editor), alarm (hour, minute, text), "
                   "timer (seconds ou minutes), key (home|voltar|recentes|bloquear|acordar), media (tocar|pausar|proxima|anterior|parar), volume "
                   "(mais|menos|mudo, times), brightness (level 0-100), wifi (state on|off), screenshot (só com aprovação, fica no PC). "
                   "Nunca digita PIN, nunca toca na tela e nunca lê mensagens.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "devices | status | open_app | find_app | open_url | dial | sms | alarm | timer | key | media | volume | brightness | wifi | screenshot"},
        "app": {"type": "STRING", "description": "open_app/find_app: nome (WhatsApp, YouTube...) ou pacote"},
        "url": {"type": "STRING", "description": "open_url: endereço http(s)"},
        "number": {"type": "STRING", "description": "dial/sms: número com DDD"},
        "text": {"type": "STRING", "description": "sms: mensagem; alarm: nome do alarme"},
        "hour": {"type": "INTEGER"}, "minute": {"type": "INTEGER"}, "seconds": {"type": "INTEGER"}, "minutes": {"type": "NUMBER"},
        "key": {"type": "STRING", "description": "key/media/volume: qual (ex.: home, tocar, mais)"},
        "times": {"type": "INTEGER", "description": "volume: quantos passos"},
        "level": {"type": "INTEGER", "description": "brightness 0-100"},
        "state": {"type": "STRING", "description": "wifi: on | off"},
        "serial": {"type": "STRING", "description": "só se houver mais de um celular"}}, "required": ["action"]},
}
