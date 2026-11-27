"""Cofre de conhecimento local, leve e opt-in.

O módulo indexa apenas pastas explicitamente autorizadas, em uma chamada pontual.
Não monitora diretórios, não faz upload, não executa arquivos e mantém somente
metadados e trechos limitados. A busca usa tokenização simples para não exigir
banco ou modelo pesado no startup.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_STATE = _ROOT / "memory" / "knowledge_vault.json"
_DEFAULT_ROOT = _ROOT / "knowledge"
_MAX_ROOTS = 20
_MAX_FILES_PER_INDEX = 500
_MAX_FILE_BYTES = 2 * 1024 * 1024
_MAX_TOTAL_BYTES = 64 * 1024 * 1024
_MAX_EXCERPT = 1200
_MAX_RESULTS = 20
_TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".json", ".csv", ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".yaml", ".yml", ".toml", ".ini", ".log", ".rst", ".gd", ".cs", ".cpp", ".h"}


def _clean(value: Any, limit: int = 240) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _tokens(value: Any) -> list[str]:
    return [token for token in re.findall(r"[\wÀ-ÿ]{2,}", str(value or "").lower()) if token not in {"para", "como", "sobre", "this", "that", "with", "from"}]


def _default() -> dict[str, Any]:
    return {"schema": 1, "roots": [], "documents": [], "updated_at": None, "local_only": True}


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_STATE.read_text(encoding="utf-8")) if _STATE.exists() else _default()
        return data if isinstance(data, dict) else _default()
    except (OSError, ValueError, TypeError):
        return _default()


def _save(data: dict[str, Any]) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="knowledge_vault_", suffix=".tmp", dir=_STATE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, _STATE)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def _resolve_root(value: Any) -> Path | None:
    text = _clean(value, 500)
    if not text:
        return None
    try:
        path = Path(text).expanduser().resolve()
        return path if path.exists() and path.is_dir() else None
    except (OSError, RuntimeError, ValueError):
        return None


def _read_text(path: Path) -> str:
    if path.suffix.lower() not in _TEXT_EXTENSIONS:
        if path.suffix.lower() != ".pdf":
            return ""
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            return "\n".join((page.extract_text() or "") for page in reader.pages[:20])
        except Exception:
            return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return ""


def _excerpt(text: str, query_tokens: list[str]) -> str:
    normalized = " ".join(text.split())
    if not normalized:
        return ""
    if not query_tokens:
        return normalized[:_MAX_EXCERPT]
    lower = normalized.lower()
    positions = [lower.find(token) for token in query_tokens if lower.find(token) >= 0]
    start = max(0, min(positions) - 180) if positions else 0
    return normalized[start:start + _MAX_EXCERPT]


def _iter_files(root: Path):
    try:
        for path in root.rglob("*"):
            if path.is_file() and path.suffix.lower() in _TEXT_EXTENSIONS.union({".pdf"}) and not any(part.startswith(".") for part in path.parts if part != root.name):
                yield path
    except (OSError, RuntimeError):
        return


def _index(data: dict[str, Any], roots: list[str], max_files: int) -> dict[str, Any]:
    documents: list[dict[str, Any]] = []
    seen: set[str] = set()
    total_bytes = 0
    files_seen = 0
    for root_text in roots:
        root = _resolve_root(root_text)
        if root is None:
            continue
        for path in _iter_files(root):
            if files_seen >= max_files or total_bytes >= _MAX_TOTAL_BYTES:
                break
            try:
                size = path.stat().st_size
                resolved = str(path.resolve())
            except OSError:
                continue
            if resolved in seen or size > _MAX_FILE_BYTES:
                continue
            text = _read_text(path)
            if not text.strip():
                continue
            seen.add(resolved)
            total_bytes += size
            files_seen += 1
            documents.append({"path": resolved, "name": path.name, "extension": path.suffix.lower(), "size": size, "sha256": hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16], "text": text[:12000]})
    data["documents"] = documents
    data["updated_at"] = datetime.now().replace(microsecond=0).isoformat(sep=" ")
    _save(data)
    return {"indexed": len(documents), "bytes": total_bytes, "roots": roots, "limited": files_seen >= max_files or total_bytes >= _MAX_TOTAL_BYTES}


def knowledge_vault(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 32).lower()
    data = _load()
    roots = data.get("roots", []) if isinstance(data.get("roots"), list) else []

    if action == "status":
        return {"ok": True, "local_only": True, "roots": roots, "documents": len(data.get("documents", [])), "updated_at": data.get("updated_at"), "limits": {"max_files": _MAX_FILES_PER_INDEX, "max_file_bytes": _MAX_FILE_BYTES, "max_total_bytes": _MAX_TOTAL_BYTES}, "message": "O cofre só indexa quando você pedir."}

    if action in {"add_root", "authorize_root"}:
        root = _resolve_root(args.get("path") or args.get("root"))
        if root is None:
            return {"ok": False, "message": "A pasta não existe ou não é um diretório."}
        resolved = str(root)
        if resolved not in roots:
            if len(roots) >= _MAX_ROOTS:
                return {"ok": False, "message": "Limite de pastas autorizadas atingido."}
            roots.append(resolved)
            data["roots"] = roots
            _save(data)
        return {"ok": True, "root": resolved, "roots": roots, "message": "Pasta autorizada somente para indexação sob demanda."}

    if action in {"remove_root", "revoke_root"}:
        root = _resolve_root(args.get("path") or args.get("root"))
        wanted = str(root) if root else _clean(args.get("path") or args.get("root"), 500)
        data["roots"] = [item for item in roots if item != wanted]
        _save(data)
        return {"ok": True, "removed": wanted, "roots": data["roots"]}

    if action in {"index", "refresh"}:
        selected = args.get("roots") or roots or [str(_DEFAULT_ROOT)]
        if isinstance(selected, str):
            selected = [selected]
        selected = [_clean(item, 500) for item in selected[:_MAX_ROOTS]]
        return {"ok": True, "local_only": True, **_index(data, selected, max(1, min(_MAX_FILES_PER_INDEX, int(args.get("max_files", _MAX_FILES_PER_INDEX) or _MAX_FILES_PER_INDEX))))}

    if action in {"search", "find", "query"}:
        query = _clean(args.get("query") or args.get("text"), 300)
        qtokens = _tokens(query)
        if not qtokens:
            return {"ok": False, "message": "Informe um termo para pesquisar."}
        results = []
        for doc in data.get("documents", []) if isinstance(data.get("documents"), list) else []:
            text = str(doc.get("text", ""))
            lower = text.lower()
            score = sum(lower.count(token) for token in qtokens)
            name_score = sum(token in str(doc.get("name", "")).lower() for token in qtokens) * 3
            score += name_score
            if score:
                results.append({"path": doc.get("path"), "name": doc.get("name"), "score": score, "excerpt": _excerpt(text, qtokens)})
        results.sort(key=lambda item: (-int(item["score"]), str(item.get("name", ""))))
        return {"ok": True, "query": query, "results": results[:max(1, min(_MAX_RESULTS, int(args.get("limit", 10) or 10)))], "indexed_at": data.get("updated_at"), "local_only": True}

    if action in {"clear", "purge"}:
        if not bool(args.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": "Apagar o índice local exige confirmed=true."}
        data["documents"] = []
        _save(data)
        return {"ok": True, "message": "Índice local apagado; as pastas autorizadas foram preservadas."}

    return {"ok": False, "message": "Ação inválida. Use status, add_root, remove_root, index, search ou clear."}


__all__ = ["knowledge_vault"]
