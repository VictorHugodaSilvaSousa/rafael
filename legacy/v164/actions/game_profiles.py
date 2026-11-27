"""Perfis de jogos seguros para PCs fracos.

O módulo registra preferências locais e faz diagnósticos pontuais. Ele não
injeta comandos, não burla anti-cheat, não altera clocks/voltagens e não mata
processos. Backups de saves são explícitos, limitados e feitos em ZIP.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_STATE = _ROOT / "memory" / "game_profiles.json"
_MAX_FILES = 2000
_MAX_BYTES = 512 * 1024 * 1024
_SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def _clean(value: Any, limit: int = 400) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_STATE.read_text(encoding="utf-8")) if _STATE.exists() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save(data: dict[str, Any]) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="game_profiles_", suffix=".tmp", dir=_STATE.parent)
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


def _files(path: Path):
    if path.is_file():
        yield path
        return
    count = 0
    for current, dirs, names in os.walk(path, topdown=True, followlinks=False):
        dirs[:] = [name for name in dirs if name not in _SKIP and not (Path(current) / name).is_symlink()]
        for name in names:
            candidate = Path(current) / name
            if candidate.is_symlink():
                continue
            yield candidate
            count += 1
            if count >= _MAX_FILES:
                return


def _diagnose() -> dict[str, Any]:
    try:
        import psutil
    except Exception:
        return {"ok": False, "message": "psutil não está disponível; diagnóstico reduzido indisponível."}
    try:
        vm = psutil.virtual_memory()
        load = psutil.cpu_percent(interval=0.25)
        disk = psutil.disk_usage(str(Path.home()))
        return {"ok": True, "cpu_percent": load, "ram_percent": vm.percent, "ram_available_bytes": vm.available, "disk_free_bytes": disk.free, "process_count": len(psutil.pids()), "recommendations": [
            "Feche programas pesados antes de iniciar o jogo." if load >= 80 else "CPU em faixa aceitável.",
            "Reduza texturas e sombras se a memória ficar alta." if vm.percent >= 80 else "Memória em faixa aceitável.",
            "Nenhuma alteração automática de clocks ou processos foi feita.",
        ]}
    except Exception as exc:
        return {"ok": False, "message": f"Falha no diagnóstico: {exc}"}


def _manifest(root: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in _files(root):
        try:
            relative = str(item.relative_to(root)).replace("\\", "/")
            size = item.stat().st_size
            digest = None
            # Comparação sob demanda: limita a leitura para não transformar um inventário em carga contínua.
            if size <= 64 * 1024 * 1024:
                hasher = hashlib.sha256()
                with item.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        hasher.update(chunk)
                digest = hasher.hexdigest()
            result[relative.casefold()] = {"path": relative, "bytes": size, "sha256": digest, "extension": item.suffix.lower()}
        except (OSError, ValueError):
            continue
    return result


def game_profiles(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 50).lower()
    data = _load()
    profiles = data.setdefault("profiles", {})
    confirmed = bool(args.get("confirmed", False))

    if action in {"status", "diagnose", "diagnostic"}:
        result = {"ok": True, "active_profile": data.get("active_profile"), "profiles": list(profiles.keys()), "safe_limits": {"no_clock_changes": True, "no_process_kill": True, "no_input_injection": True}}
        if action != "status":
            result["diagnostic"] = _diagnose()
        return result

    if action in {"list", "list_profiles"}:
        return {"ok": True, "profiles": list(profiles.values()), "active_profile": data.get("active_profile")}

    if action in {"create", "create_profile"}:
        game = _clean(args.get("game_name") or args.get("name"), 120)
        if not game:
            return {"ok": False, "message": "Informe o nome do jogo."}
        key = game.lower()
        profile = {"id": key, "game_name": game, "preset": _clean(args.get("preset", "balanced"), 40).lower() or "balanced", "process_name": _clean(args.get("process_name"), 120), "launch_arguments": [], "created_at": datetime.now().isoformat(timespec="seconds"), "notes": "Perfil informativo; não modifica clocks, drivers ou anti-cheat."}
        profiles[key] = profile
        data["profiles"] = profiles
        _save(data)
        return {"ok": True, "profile": profile}

    if action in {"activate", "use"}:
        key = _clean(args.get("game_name") or args.get("profile_id"), 120).lower()
        if key not in profiles:
            return {"ok": False, "message": "Perfil não encontrado; crie-o primeiro."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Ativar um perfil exige confirmed=true; ele apenas salva a preferência local."}
        data["active_profile"] = key
        data["active_at"] = datetime.now().isoformat(timespec="seconds")
        _save(data)
        return {"ok": True, "active_profile": profiles[key], "message": "Perfil local ativado. Nenhuma configuração perigosa foi alterada."}

    if action in {"save_backup", "backup_saves", "backup_preview"}:
        raw_paths = args.get("save_paths") or args.get("paths") or []
        if isinstance(raw_paths, str):
            raw_paths = [raw_paths]
        if not isinstance(raw_paths, list) or not raw_paths:
            return {"ok": False, "message": "Informe save_paths com um ou mais caminhos locais de saves."}
        selected = []
        total = 0
        for raw in raw_paths[:20]:
            path = Path(_clean(raw, 1000)).expanduser()
            if not path.exists() or path.is_symlink():
                continue
            for item in _files(path):
                try:
                    size = item.stat().st_size
                except OSError:
                    continue
                if total + size > _MAX_BYTES:
                    break
                selected.append((item, path))
                total += size
        output = Path(_clean(args.get("output_path"), 1000)).expanduser() if args.get("output_path") else Path.home() / "Documents" / f"Rafael_saves_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        preview = {"ok": True, "preview_only": True, "files": len(selected), "bytes": total, "output_path": str(output), "message": "Revise a prévia; nenhum save foi alterado."}
        if action == "backup_preview" or not confirmed:
            preview["requires_confirmation"] = True
            return preview
        if output.exists():
            return {"ok": False, "message": "O ZIP de destino já existe; escolha outro nome para não sobrescrever."}
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
                for item, base in selected:
                    archive.write(item, item.relative_to(base.parent))
            return {"ok": True, "output_path": str(output), "files": len(selected), "bytes": total}
        except OSError as exc:
            output.unlink(missing_ok=True)
            return {"ok": False, "message": f"Falha ao criar backup: {exc}"}

    if action in {"library_inventory", "library", "installed_games"}:
        root = Path(_clean(args.get("path"), 1000)).expanduser()
        if not root.exists() or not root.is_dir():
            return {"ok": False, "message": "Informe a pasta raiz da biblioteca de jogos."}
        entries = []
        try:
            children = sorted(root.iterdir(), key=lambda item: item.name.casefold())
        except OSError as exc:
            return {"ok": False, "message": f"Não foi possível ler a biblioteca: {exc}"}
        for child in children[:200]:
            if not child.is_dir() or child.name in _SKIP or child.is_symlink():
                continue
            exe_count = 0
            bytes_total = 0
            for item in _files(child):
                try:
                    bytes_total += item.stat().st_size
                    exe_count += int(item.suffix.lower() in {".exe", ".app", ".sh"})
                except OSError:
                    continue
            entries.append({"name": child.name, "path": str(child), "bytes": bytes_total, "executable_candidates": exe_count})
        return {"ok": True, "path": str(root), "games": entries, "read_only": True, "message": "Inventário somente leitura; nenhum jogo foi aberto ou removido."}

    if action in {"mod_compare", "compare_mods"}:
        first = Path(_clean(args.get("path"), 1000)).expanduser()
        second = Path(_clean(args.get("path_b") or args.get("compare_path"), 1000)).expanduser()
        if not first.is_dir() or not second.is_dir():
            return {"ok": False, "message": "Informe path e path_b como duas pastas locais de mods."}
        left, right = _manifest(first), _manifest(second)
        same = sorted(set(left) & set(right))
        only_left = sorted(set(left) - set(right))
        only_right = sorted(set(right) - set(left))
        changed = [name for name in same if left[name].get("bytes") != right[name].get("bytes") or left[name].get("sha256") != right[name].get("sha256")]
        return {"ok": True, "only_in_first": only_left[:300], "only_in_second": only_right[:300], "same_names_changed_size": changed[:300], "read_only": True, "message": "Comparação somente leitura; nenhum mod foi instalado, removido ou ativado."}

    if action in {"stream_profile", "streaming_profile"}:
        game = _clean(args.get("game_name") or args.get("name"), 120)
        if not game:
            return {"ok": False, "message": "Informe o nome do jogo para o perfil de transmissão."}
        stream = {"game_name": game, "resolution": _clean(args.get("resolution", "1920x1080"), 30), "recording_path": _clean(args.get("recording_path"), 1000), "apps": ["jogo", "gravador"], "created_at": datetime.now().isoformat(timespec="seconds"), "note": "Apenas checklist local; não inicia captura nem publica conteúdo."}
        if not confirmed:
            return {"ok": True, "preview_only": True, "profile": stream, "requires_confirmation": True, "message": "Prévia pronta; nenhum gravador foi iniciado."}
        data.setdefault("stream_profiles", []).append(stream)
        data["stream_profiles"] = data["stream_profiles"][-50:]
        _save(data)
        return {"ok": True, "profile": stream, "message": "Perfil de transmissão salvo localmente; nada foi iniciado automaticamente."}

    if action in {"mod_manifest", "mods"}:
        root = Path(_clean(args.get("path"), 1000)).expanduser()
        if not root.exists() or not root.is_dir():
            return {"ok": False, "message": "Informe a pasta local do mod."}
        files = []
        for item in _files(root):
            try:
                files.append({"path": str(item), "bytes": item.stat().st_size, "extension": item.suffix.lower()})
            except OSError:
                pass
        return {"ok": True, "path": str(root), "files": files[:300], "read_only": True, "message": "Manifesto somente leitura; nenhum mod foi instalado ou executado."}

    return {"ok": False, "message": "Ação inválida. Use status, diagnose, library_inventory, list, create, activate, backup_preview, backup_saves, mod_manifest, mod_compare ou stream_profile."}


__all__ = ["game_profiles"]
