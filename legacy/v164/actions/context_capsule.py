"""Cápsula de contexto explícita e local para continuidade de tarefas.

A cápsula guarda apenas objetivo, decisões, arquivos, pendências e preferências
fornecidos pelo usuário. Não captura microfone, áudio, câmera ou tela, não cria
workers e possui limites rígidos de tamanho. Segredos comuns são mascarados antes
da persistência; o usuário pode pré-visualizar, carregar ou apagar cápsulas.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_CAPSULE_DIR = _ROOT / "memory" / "context_capsules"
_MAX_CAPSULES = 40
_MAX_ITEMS = 40
_MAX_TEXT = 1200

_SECRET_PATTERNS = (
    (re.compile(r"(?i)(api[_-]?key|token|secret|password|senha)\s*[:=]\s*[^\s,;]+"), r"\1=[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[GOOGLE_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[API_KEY]"),
    (re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), "[CPF]"),
    (re.compile(r"(?i)\b[^\s/]+@[^\s/]+\.[A-Za-z]{2,}\b"), "[EMAIL]"),
)


def _clean(value: Any, limit: int = _MAX_TEXT) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _mask(value: Any) -> str:
    text = _clean(value)
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _stamp() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def _slug(value: Any) -> str:
    text = re.sub(r"[^a-zA-Z0-9_-]+", "-", _clean(value, 80).strip().lower()).strip("-")
    return text or "sessao"


def _path_for(capsule_id: str) -> Path:
    return _CAPSULE_DIR / f"{_slug(capsule_id)[:48]}.json"


def _safe_list(value: Any, limit: int = _MAX_ITEMS) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [_mask(item) for item in value[:limit] if _clean(item)]


def _load(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="capsule_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        try:
            os.unlink(temp_name)
        except OSError:
            pass


def _capsules() -> list[dict[str, Any]]:
    result = []
    if not _CAPSULE_DIR.exists():
        return result
    for path in sorted(_CAPSULE_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        item = _load(path)
        if item:
            item["path"] = str(path)
            result.append(item)
    return result[:_MAX_CAPSULES]


def _build(args: dict[str, Any], capsule_id: str) -> dict[str, Any]:
    return {
        "schema": 1,
        "id": _slug(capsule_id),
        "created_at": _stamp(),
        "updated_at": _stamp(),
        "local_only": True,
        "privacy": {"audio": False, "microphone": False, "camera": False, "screen": False, "secrets_masked": True},
        "objective": _mask(args.get("objective") or args.get("goal") or args.get("topic")),
        "decisions": _safe_list(args.get("decisions")),
        "files": _safe_list(args.get("files") or args.get("file_paths")),
        "pending": _safe_list(args.get("pending") or args.get("open_questions")),
        "preferences": {str(k)[:60]: _mask(v) for k, v in (args.get("preferences") or {}).items()} if isinstance(args.get("preferences"), dict) else {},
        "notes": _mask(args.get("notes") or args.get("summary")),
    }


def context_capsule(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    """Gerencia cápsulas de contexto sem iniciar captura ou serviço residente."""
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 32).lower()
    capsule_id = _slug(args.get("capsule_id") or args.get("session") or args.get("name") or "sessao-atual")

    if action in {"status", "list", "list_capsules"}:
        items = [{k: item.get(k) for k in ("id", "created_at", "updated_at", "objective", "path")} for item in _capsules()]
        return {"ok": True, "capsules": items, "local_only": True, "message": "A cápsula não grava áudio, câmera ou tela."}

    if action in {"preview", "show", "preview_save"}:
        existing = _load(_path_for(capsule_id))
        data = existing or _build(args, capsule_id)
        data.pop("path", None)
        return {"ok": True, "preview_only": True, "capsule": data, "message": "Prévia; nada foi salvo."}

    if action in {"save", "create", "update"}:
        data = _build(args, capsule_id)
        old = _load(_path_for(capsule_id))
        if old:
            data["created_at"] = old.get("created_at", data["created_at"])
        _atomic_write(_path_for(capsule_id), data)
        return {"ok": True, "saved": True, "capsule": data, "path": str(_path_for(capsule_id)), "message": "Cápsula salva localmente com segredos mascarados."}

    if action in {"load", "continue", "resume"}:
        data = _load(_path_for(capsule_id))
        if not data:
            return {"ok": False, "message": "Cápsula não encontrada. Use list_capsules ou informe outro capsule_id."}
        return {"ok": True, "capsule": data, "message": "Cápsula carregada; nenhum dispositivo foi ativado."}

    if action in {"delete", "remove"}:
        if not bool(args.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": "Apagar uma cápsula exige confirmed=true."}
        path = _path_for(capsule_id)
        if not path.exists():
            return {"ok": False, "message": "Cápsula não encontrada; nada foi apagado."}
        path.unlink()
        return {"ok": True, "deleted": capsule_id, "message": "Cápsula apagada."}

    if action in {"purge", "delete_all", "clear"}:
        if not bool(args.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": "Apagar todas as cápsulas exige confirmed=true."}
        removed = 0
        for path in _CAPSULE_DIR.glob("*.json") if _CAPSULE_DIR.exists() else []:
            try:
                path.unlink(); removed += 1
            except OSError:
                pass
        return {"ok": True, "removed": removed, "message": "Cápsulas antigas apagadas."}

    return {"ok": False, "message": "Ação inválida. Use status, preview, save, load, delete ou purge."}


__all__ = ["context_capsule"]
