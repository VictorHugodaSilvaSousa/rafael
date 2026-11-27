"""Guardião defensivo local sem monitoramento contínuo de rede.

O módulo mantém apenas verificações pontuais de falhas de login, comparação
segura da inicialização e bloqueio manual. Não captura tráfego, não desbloqueia
o Windows e não substitui antivírus ou firewall.
"""
from __future__ import annotations

from typing import Any

from actions.security_sentinel import login_failures
from actions.startup_monitor import compare_and_save
from actions.security_actions import secure_leave

_NETWORK_DISABLED_MESSAGE = (
    "O monitoramento de redes foi desativado para reduzir o uso de CPU e memória. "
    "O Rafael mantém apenas verificações locais de login e inicialização."
)


def security_guardian(
    action: str = "status",
    confirmed: bool = False,
    interval_seconds: float = 30.0,
) -> dict[str, Any]:
    """Executa somente verificações defensivas locais e pontuais."""
    del confirmed, interval_seconds
    action = str(action or "status").strip().lower()

    if action == "status":
        return {
            "ok": True,
            "defensive_only": True,
            "network_monitoring": False,
            "capabilities": [
                "consulta de tentativas de login falhas",
                "comparação de inicialização do sistema",
                "bloqueio manual de emergência",
            ],
            "disabled": ["monitoramento contínuo de Wi-Fi, Bluetooth e dispositivos"],
            "not_capabilities": [
                "não captura payloads",
                "não desbloqueia o Windows",
                "não substitui antivírus ou firewall",
                "não apaga arquivos automaticamente",
            ],
        }

    if action == "check":
        login = login_failures()
        try:
            startup = compare_and_save()
        except Exception as exc:
            startup = {"ok": False, "message": f"Falha na comparação de inicialização: {exc}"}
        return {
            "ok": True,
            "network_monitoring": False,
            "login": login,
            "startup": startup,
        }

    if action in {"start", "stop"}:
        return {
            "ok": False,
            "disabled": True,
            "network_monitoring": False,
            "message": _NETWORK_DISABLED_MESSAGE,
        }

    if action == "panic":
        return {
            "ok": True,
            "panic": secure_leave(True),
            "message": "Computador bloqueado; o Rafael não tenta desbloqueá-lo.",
        }

    return {
        "ok": False,
        "message": "Ação inválida: use status, check ou panic.",
    }
