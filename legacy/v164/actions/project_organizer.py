"""Organização local, leve e reversível de arquivos e projetos.

Todas as varreduras são limitadas ao caminho informado. O módulo não varre o
computador inteiro, não executa arquivos e não apaga nada automaticamente.
Ações de escrita, movimentação, criação ou backup exigem ``confirmed=True``.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from core import privacy

_MAX_FILES = 800
_MAX_HASH_BYTES = 64 * 1024 * 1024
_MAX_BACKUP_BYTES = 512 * 1024 * 1024
_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build"}
_SECRET_NAMES = {".env", ".env.local", "api_keys.json", "credentials.json", "token.json", "secrets.json"}


def _clean(value: Any, limit: int = 400) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _root(path_value: Any) -> Path | None:
    text = _clean(path_value, 1000)
    if not text:
        return None
    aliases = {"desktop": Path.home() / "Desktop", "downloads": Path.home() / "Downloads", "documents": Path.home() / "Documents", "home": Path.home()}
    path = aliases.get(text.lower(), Path(text).expanduser())
    try:
        resolved = path.resolve()
    except OSError:
        return None
    if not resolved.exists() or not resolved.is_dir() or resolved == resolved.anchor or privacy.blocked_path(resolved):
        return None
    return resolved


def _iter_files(root: Path, limit: int = _MAX_FILES) -> Iterable[Path]:
    count = 0
    try:
        for current, dirs, names in os.walk(root, topdown=True, followlinks=False):
            dirs[:] = [name for name in dirs if name not in _SKIP_DIRS and not (Path(current) / name).is_symlink()
                       and not privacy.blocked_path(Path(current) / name, fast=True)]
            for name in names:
                candidate = Path(current) / name
                if candidate.is_symlink():
                    continue
                yield candidate
                count += 1
                if count >= limit:
                    return
    except OSError:
        return


def _file_item(path: Path, root: Path) -> dict[str, Any]:
    try:
        stat = path.stat()
        size = int(stat.st_size)
        modified = datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")
    except OSError:
        size, modified = 0, None
    try:
        relative = str(path.relative_to(root))
    except ValueError:
        relative = str(path)
    return {"path": str(path), "relative": relative, "name": path.name, "extension": path.suffix.lower() or "[sem extensão]", "size": size, "modified": modified}


def _hash(path: Path) -> str | None:
    try:
        if path.stat().st_size > _MAX_HASH_BYTES:
            return None
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def _safe_name(name: str) -> str:
    cleaned = _clean(name, 120)
    return cleaned.replace("/", "_").replace("\\", "_").replace(":", "_") or "projeto"


def _excluded(path: Path) -> bool:
    lowered = path.name.lower()
    if privacy.blocked_path(path, fast=True):
        return True
    return path.name in _SECRET_NAMES or lowered.endswith((".key", ".pem", ".p12", ".pfx")) or any(part in _SECRET_NAMES for part in path.parts)


def _manifest(root: Path, limit: int = _MAX_FILES) -> list[dict[str, Any]]:
    return [_file_item(path, root) for path in _iter_files(root, limit)]


def _save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + "_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def project_organizer(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 50).lower()
    root = _root(args.get("path") or args.get("root_path"))
    confirmed = bool(args.get("confirmed", False))

    if action == "status":
        return {"ok": True, "local_only": True, "limits": {"max_files": _MAX_FILES, "max_hash_bytes": _MAX_HASH_BYTES, "max_backup_bytes": _MAX_BACKUP_BYTES}, "skipped": sorted(_SKIP_DIRS)}

    if action in {"analyze", "analisar", "structure", "estrutura", "identify"}:
        if root is None:
            return {"ok": False, "message": "Informe uma pasta existente (Downloads, Desktop ou um caminho)."}
        from core.folder_analyzer import analyze

        return analyze(root)

    if action in {"inbox_preview", "preview", "list_files"}:
        if root is None:
            return {"ok": False, "message": "Informe uma pasta existente, como Downloads, Desktop ou um caminho local."}
        files = _manifest(root)
        groups: dict[str, int] = {}
        for item in files:
            groups[item["extension"]] = groups.get(item["extension"], 0) + 1
        return {"ok": True, "path": str(root), "files": files[:200], "count": len(files), "by_extension": groups, "preview_only": True}

    if action in {"space_report", "largest"}:
        if root is None:
            return {"ok": False, "message": "Informe uma pasta existente para o relatório de espaço."}
        items = _manifest(root)
        largest = sorted(items, key=lambda item: int(item.get("size", 0)), reverse=True)[: max(1, min(100, int(args.get("count", 20) or 20)))]
        return {"ok": True, "path": str(root), "files_scanned": len(items), "largest": largest, "total_bytes": sum(int(item.get("size", 0)) for item in items), "read_only": True}

    if action in {"duplicates", "find_duplicates"}:
        if root is None:
            return {"ok": False, "message": "Informe a pasta para procurar duplicados."}
        groups: dict[tuple[int, str], list[str]] = {}
        scanned = 0
        for path in _iter_files(root):
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size == 0 or size > _MAX_HASH_BYTES:
                continue
            digest = _hash(path)
            if digest:
                groups.setdefault((size, digest), []).append(str(path))
                scanned += 1
        duplicates = [{"size": size, "sha256": digest, "paths": paths} for (size, digest), paths in groups.items() if len(paths) > 1]
        return {"ok": True, "path": str(root), "groups": duplicates[:100], "duplicate_groups": len(duplicates), "files_hashed": scanned, "read_only": True}

    if action in {"organize_preview", "rename_preview"}:
        if root is None:
            return {"ok": False, "message": "Informe a pasta para preparar a prévia."}
        plan = []
        for path in _iter_files(root, limit=300):
            if path.parent != root or _excluded(path):
                continue
            folder = (path.suffix.lower().lstrip(".") or "sem_extensao").replace(" ", "_")
            destination = root / folder / path.name
            plan.append({"source": str(path), "destination": str(destination), "reason": "agrupar por extensão"})
        return {"ok": True, "path": str(root), "plan": plan, "preview_only": True, "message": "Prévia pronta; nada foi movido."}

    if action in {"organize", "apply_organization"}:
        if root is None:
            return {"ok": False, "message": "Informe a pasta para organizar."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Organizar arquivos exige confirmed=true após revisar a prévia."}
        moved = []
        skipped = []
        for path in list(_iter_files(root, limit=300)):
            if path.parent != root or _excluded(path):
                continue
            folder = (path.suffix.lower().lstrip(".") or "sem_extensao").replace(" ", "_")
            destination_dir = root / folder
            destination_dir.mkdir(exist_ok=True)
            destination = destination_dir / path.name
            if destination.exists():
                stem, suffix = path.stem, path.suffix
                index = 2
                while destination.exists() and index < 1000:
                    destination = destination_dir / f"{stem}_{index}{suffix}"
                    index += 1
            try:
                shutil.move(str(path), str(destination))
                moved.append({"source": str(path), "destination": str(destination)})
            except OSError as exc:
                skipped.append({"path": str(path), "error": str(exc)})
        return {"ok": True, "moved": moved, "skipped": skipped, "message": f"{len(moved)} arquivo(s) organizado(s)."}

    if action in {"project_init", "create_project"}:
        name = _safe_name(args.get("project_name") or args.get("name"))
        base = _root(args.get("root_path")) if args.get("root_path") else Path.home() / "Documents" / "RafaelProjects"
        if base is None:
            base = Path.home() / "Documents" / "RafaelProjects"
        target = (base / name).resolve()
        if target.exists():
            return {"ok": False, "message": f"O projeto já existe em {target}; nada foi sobrescrito."}
        if not confirmed:
            return {"ok": True, "preview_only": True, "path": str(target), "folders": ["src", "tests", "docs", "assets", "backups"], "message": "Prévia pronta; confirme para criar os arquivos."}
        try:
            for folder in ("src", "tests", "docs", "assets", "backups"):
                (target / folder).mkdir(parents=True, exist_ok=True)
            (target / "README.md").write_text(f"# {name}\n\nCriado pelo Rafael em {datetime.now().date().isoformat()}.\n", encoding="utf-8")
            return {"ok": True, "path": str(target), "created": ["src", "tests", "docs", "assets", "backups", "README.md"]}
        except OSError as exc:
            return {"ok": False, "message": f"Não foi possível criar o projeto: {exc}"}

    if action in {"backup_preview", "backup"}:
        if root is None:
            return {"ok": False, "message": "Informe a pasta do projeto para o backup."}
        output = Path(_clean(args.get("output_path"), 1000)).expanduser() if args.get("output_path") else root.parent / f"{root.name}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        files = [path for path in _iter_files(root) if not _excluded(path)]
        total = 0
        selected = []
        for path in files:
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if total + size > _MAX_BACKUP_BYTES:
                continue
            selected.append(path)
            total += size
        if action == "backup_preview" or not confirmed:
            return {"ok": True, "preview_only": True, "path": str(root), "output_path": str(output), "files": len(selected), "bytes": total, "excluded_secrets": True, "message": "Prévia pronta; confirme para criar o ZIP."}
        if output.exists():
            return {"ok": False, "message": "O arquivo de backup já existe; escolha outro destino para não sobrescrever."}
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
                for path in selected:
                    archive.write(path, path.relative_to(root))
            manifest = {"created_at": datetime.now().isoformat(timespec="seconds"), "source": str(root), "files": len(selected), "bytes": total, "excluded_secrets": True}
            _save_json(output.with_suffix(output.suffix + ".manifest.json"), manifest)
            return {"ok": True, "output_path": str(output), "manifest": manifest}
        except (OSError, zipfile.BadZipFile) as exc:
            try:
                output.unlink(missing_ok=True)
            except OSError:
                pass
            return {"ok": False, "message": f"Falha no backup: {exc}"}

    return {"ok": False, "message": "Ação inválida. Use status, inbox_preview, space_report, duplicates, organize_preview, organize, project_init, backup_preview ou backup."}


__all__ = ["project_organizer"]
