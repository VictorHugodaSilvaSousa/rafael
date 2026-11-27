"""Consultas locais sob demanda para desempenho, rede, foco e OCR do Rafael.

Este módulo não inicia workers, não captura teclado, câmera, tela ou áudio e não
altera configurações do Windows. Ações de foco continuam reversíveis e exigem a
confirmação que já existe no módulo de foco.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from actions.file_processor import file_processor
from actions.local_sentinel import network_snapshot, recent_alerts, sentinel_status
from actions.media_focus import media_focus
from actions.system_monitor import get_resource_monitor, get_system_status


_ACTIONS = {"overview", "performance", "network", "alerts", "focus", "ocr", "privacy"}


def _bounded_samples(value: Any) -> int:
    try:
        return min(5, max(1, int(value)))
    except (TypeError, ValueError):
        return 1


def local_operations_center(
    action: str = "overview",
    confirmed: bool = False,
    file_path: str = "",
    samples: Any = 1,
    focus_action: str = "status",
) -> dict[str, Any]:
    """Run a local, bounded query or an explicitly confirmed focus action."""
    selected = str(action or "overview").strip().lower()
    if selected not in _ACTIONS:
        return {"ok": False, "message": "Ação inválida. Use overview, performance, network, alerts, focus, ocr ou privacy."}

    if selected == "privacy":
        return {
            "ok": True,
            "workers_started": False,
            "captures": {"keyboard": False, "webcam": False, "screen": False, "audio": False},
            "ocr": "Processa somente o arquivo indicado pelo usuário; nenhum arquivo é retido por este módulo.",
            "note": "Instalações, alterações de rede, processos, limpeza e envios continuam fora deste centro e exigem confirmação específica.",
        }

    if selected == "performance":
        count = _bounded_samples(samples)
        return get_resource_monitor("snapshot" if count == 1 else "sample", interval_seconds=0.2, samples=count)

    if selected == "network":
        return network_snapshot()

    if selected == "alerts":
        return recent_alerts(limit=25)

    if selected == "focus":
        return media_focus(str(focus_action or "status"), confirmed=bool(confirmed))

    if selected == "ocr":
        candidate = Path(str(file_path or "").strip())
        if not str(candidate):
            return {"ok": False, "requires_file_path": True, "message": "Informe o caminho de uma imagem para o OCR local."}
        if not candidate.is_file():
            return {"ok": False, "message": "O arquivo indicado não existe ou não é um arquivo."}
        result = file_processor({"file_path": str(candidate), "action": "ocr"})
        return {"ok": True, "file": candidate.name, "result": result, "retained": False}

    return {
        "ok": True,
        "workers_started": False,
        "performance": get_system_status(),
        "network": network_snapshot(),
        "sentinel": sentinel_status(),
        "focus": media_focus("status"),
        "note": "Resumo local sob demanda; todos os monitores contínuos continuam desligados até uma ativação confirmada.",
    }


__all__ = ["local_operations_center"]
