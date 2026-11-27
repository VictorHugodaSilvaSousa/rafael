"""Automações locais e opt-in para períodos de inatividade.

Este módulo nunca inicia um worker na importação. A Sentinela chama
``run_idle_cycle`` apenas quando seus próprios monitores foram autorizados.
As funções que removem cache, encerram processos ou acessam e-mail exigem
confirmação e/ou uma integração configurada separadamente.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import shutil
import time
from pathlib import Path
from typing import Any, Callable

import psutil

from memory.config_manager import BASE_DIR


_STATE_PATH = BASE_DIR / "memory" / "idle_automations_state.json"
_REPORTS_DIR = BASE_DIR / "memory" / "idle_reports"
_MAX_ROOTS = 6
_MAX_FILES = 5000
_HASH_BLOCK = 1024 * 1024
_KNOWN_LAUNCHERS = {
    "steam.exe", "epicgameslauncher.exe", "battle.net.exe", "battle.net launcher.exe",
    "riotclientservices.exe", "eaapp.exe", "ubisoftconnect.exe", "gog galaxy.exe",
}


def _default_state() -> dict[str, Any]:
    return {
        "version": 1,
        "enabled": False,
        "idle_threshold_seconds": 1800,
        "duplicate_roots": [],
        "duplicate_max_files": 2000,
        "auto_duplicate_audit": False,
        "daily_report": True,
        "screen_dashboard": False,
        "last_duplicate_scan_at": 0.0,
        "last_report_day": "",
        "last_dashboard_at": 0.0,
        "last_security_alert_at": 0.0,
        "usage": {"day": "", "apps": {}, "last_at": 0.0, "last_app": ""},
    }


def _read_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def _valid_root(value: Any) -> str | None:
    try:
        path = Path(str(value)).expanduser().resolve()
    except (OSError, TypeError, ValueError):
        return None
    if not path.is_dir() or path.is_symlink():
        return None
    return str(path)


def _state(value: Any) -> dict[str, Any]:
    result = _default_state()
    if not isinstance(value, dict):
        return result
    result["enabled"] = bool(value.get("enabled", False))
    try:
        result["idle_threshold_seconds"] = min(14400, max(300, int(value.get("idle_threshold_seconds", 1800))))
    except (TypeError, ValueError):
        pass
    roots = value.get("duplicate_roots")
    if isinstance(roots, list):
        safe_roots = []
        for item in roots[:_MAX_ROOTS]:
            clean = _valid_root(item)
            if clean and clean not in safe_roots:
                safe_roots.append(clean)
        result["duplicate_roots"] = safe_roots
    try:
        result["duplicate_max_files"] = min(_MAX_FILES, max(100, int(value.get("duplicate_max_files", 2000))))
    except (TypeError, ValueError):
        pass
    for key in ("auto_duplicate_audit", "daily_report", "screen_dashboard"):
        result[key] = bool(value.get(key, result[key]))
    for key in ("last_duplicate_scan_at", "last_dashboard_at", "last_security_alert_at"):
        try:
            result[key] = float(value.get(key, 0.0) or 0.0)
        except (TypeError, ValueError):
            pass
    result["last_report_day"] = str(value.get("last_report_day", ""))[:20]
    usage = value.get("usage")
    if isinstance(usage, dict):
        apps = usage.get("apps")
        result["usage"]["day"] = str(usage.get("day", ""))[:20]
        result["usage"]["last_app"] = str(usage.get("last_app", ""))[:180]
        try:
            result["usage"]["last_at"] = float(usage.get("last_at", 0.0) or 0.0)
        except (TypeError, ValueError):
            pass
        if isinstance(apps, dict):
            cleaned: dict[str, float] = {}
            for name, seconds in list(apps.items())[:100]:
                try:
                    cleaned[str(name)[:180]] = min(86400.0, max(0.0, float(seconds)))
                except (TypeError, ValueError):
                    continue
            result["usage"]["apps"] = cleaned
    return result


def load_state() -> dict[str, Any]:
    return _state(_read_json(_STATE_PATH, _default_state()))


def _save_state(value: dict[str, Any]) -> dict[str, Any]:
    cleaned = _state(value)
    _write_json(_STATE_PATH, cleaned)
    return cleaned


def _windows_idle_seconds() -> float | None:
    """Use GetLastInputInfo only on Windows; no key or text is captured."""
    if platform.system() != "Windows":
        return None
    try:
        class LastInputInfo(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = LastInputInfo()
        info.cbSize = ctypes.sizeof(LastInputInfo)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        tick = int(ctypes.windll.kernel32.GetTickCount())
        return float((tick - int(info.dwTime)) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return None


def _foreground_app() -> str:
    if platform.system() != "Windows":
        return ""
    try:
        handle = ctypes.windll.user32.GetForegroundWindow()
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        return psutil.Process(int(pid.value)).name()[:180] if pid.value else ""
    except Exception:
        return ""


def _update_usage(state: dict[str, Any], app: str, now: float) -> None:
    usage = state["usage"]
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    if usage["day"] != day:
        usage["day"] = day
        usage["apps"] = {}
        usage["last_at"] = now
        usage["last_app"] = app
        return
    previous_at = float(usage.get("last_at", 0.0) or 0.0)
    previous_app = str(usage.get("last_app", "") or "")
    if previous_at and previous_app:
        elapsed = min(120.0, max(0.0, now - previous_at))
        usage["apps"][previous_app] = round(float(usage["apps"].get(previous_app, 0.0)) + elapsed, 2)
    usage["last_at"] = now
    usage["last_app"] = app


def daily_report_preview() -> dict[str, Any]:
    state = load_state()
    apps = state["usage"]["apps"]
    top = sorted(apps.items(), key=lambda pair: pair[1], reverse=True)[:12]
    return {
        "ok": True,
        "day": state["usage"]["day"],
        "tracked_seconds": round(sum(float(v) for v in apps.values()), 1),
        "top_apps": [{"app": name, "seconds": round(seconds, 1)} for name, seconds in top],
        "note": "A estimativa é local e amostrada pelo intervalo da Sentinela; nenhum dado é enviado para fora do PC.",
    }


def generate_daily_report() -> dict[str, Any]:
    preview = daily_report_preview()
    day = preview["day"] or time.strftime("%Y-%m-%d")
    _REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = _REPORTS_DIR / f"relatorio_{day}.md"
    lines = [f"# Relatório local de uso — {day}", "", "## Tempo estimado por aplicativo", ""]
    if preview["top_apps"]:
        for item in preview["top_apps"]:
            minutes = item["seconds"] / 60.0
            lines.append(f"- **{item['app']}**: {minutes:.1f} min")
    else:
        lines.append("- Ainda não há amostras de uso registradas hoje.")
    lines += ["", "O relatório é local, estimado e não contém conteúdo de janelas, teclas, áudio ou e-mails."]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return preview | {"saved": True, "path": str(report_path.relative_to(BASE_DIR))}


def _iter_files(roots: list[str], max_files: int) -> list[Path]:
    files: list[Path] = []
    for root_value in roots:
        root = Path(root_value)
        try:
            for current, directories, names in os.walk(root, followlinks=False):
                directories[:] = [name for name in directories if not Path(current, name).is_symlink()]
                for name in names:
                    candidate = Path(current, name)
                    if candidate.is_symlink() or not candidate.is_file():
                        continue
                    files.append(candidate)
                    if len(files) >= max_files:
                        return files
        except OSError:
            continue
    return files


def _file_digest(path: Path) -> str | None:
    digest = hashlib.blake2b(digest_size=20)
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(_HASH_BLOCK):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def audit_duplicate_files(roots: Any = None, max_files: Any = None) -> dict[str, Any]:
    """Read selected folders and produce a report; it never removes files."""
    state = load_state()
    chosen = roots if isinstance(roots, list) else state["duplicate_roots"]
    safe_roots = []
    for item in chosen[:_MAX_ROOTS] if isinstance(chosen, list) else []:
        clean = _valid_root(item)
        if clean and clean not in safe_roots:
            safe_roots.append(clean)
    if not safe_roots:
        return {"ok": False, "message": "Nenhuma pasta de documentos ou projetos foi configurada para auditoria."}
    try:
        limit = min(_MAX_FILES, max(100, int(max_files if max_files is not None else state["duplicate_max_files"])))
    except (TypeError, ValueError):
        limit = state["duplicate_max_files"]
    by_size: dict[int, list[Path]] = {}
    skipped = 0
    for path in _iter_files(safe_roots, limit):
        try:
            size = path.stat().st_size
        except OSError:
            skipped += 1
            continue
        by_size.setdefault(size, []).append(path)
    duplicate_groups = []
    for size, items in by_size.items():
        if len(items) < 2:
            continue
        by_digest: dict[str, list[Path]] = {}
        for path in items:
            value = _file_digest(path)
            if value:
                by_digest.setdefault(value, []).append(path)
        for paths in by_digest.values():
            if len(paths) > 1:
                duplicate_groups.append({"size_bytes": size, "files": [str(item) for item in paths[:20]]})
    report = {
        "ok": True,
        "roots": safe_roots,
        "scanned_files": sum(len(items) for items in by_size.values()),
        "limit": limit,
        "truncated": sum(len(items) for items in by_size.values()) >= limit,
        "skipped": skipped,
        "groups": duplicate_groups[:100],
        "deletion_performed": False,
        "message": "Auditoria concluída. Revise os grupos; o Rafael não excluiu nenhum arquivo.",
    }
    destination = BASE_DIR / "memory" / "duplicate_audit_latest.json"
    _write_json(destination, report)
    return report | {"report_path": str(destination.relative_to(BASE_DIR))}


def _cache_targets() -> list[tuple[str, Path]]:
    local = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None
    roaming = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    targets: list[tuple[str, Path]] = []
    if local:
        targets.extend([
            ("Chrome Cache", local / "Google" / "Chrome" / "User Data" / "Default" / "Cache"),
            ("Chrome Code Cache", local / "Google" / "Chrome" / "User Data" / "Default" / "Code Cache"),
            ("Edge Cache", local / "Microsoft" / "Edge" / "User Data" / "Default" / "Cache"),
            ("Brave Cache", local / "BraveSoftware" / "Brave-Browser" / "User Data" / "Default" / "Cache"),
        ])
    if roaming:
        firefox = roaming / "Mozilla" / "Firefox" / "Profiles"
        try:
            targets.extend(("Firefox cache", path / "cache2") for path in firefox.glob("*.default*"))
        except OSError:
            pass
    return [(name, path) for name, path in targets if path.is_dir() and not path.is_symlink()]


def _directory_size(path: Path) -> int:
    total = 0
    try:
        for current, _, names in os.walk(path, followlinks=False):
            for name in names:
                candidate = Path(current, name)
                if candidate.is_symlink():
                    continue
                try:
                    total += candidate.stat().st_size
                except OSError:
                    continue
    except OSError:
        pass
    return total


def browser_cache_preview() -> dict[str, Any]:
    entries = [{"name": name, "path": str(path), "size_bytes": _directory_size(path)} for name, path in _cache_targets()]
    return {
        "ok": True,
        "entries": entries,
        "total_bytes": sum(item["size_bytes"] for item in entries),
        "message": "Prévia somente de caches conhecidos de navegadores; histórico, cookies, senhas e dados de chat não fazem parte desta limpeza.",
    }


def _browser_running() -> list[str]:
    names = {"chrome.exe", "msedge.exe", "brave.exe", "firefox.exe"}
    found = []
    for item in psutil.process_iter(["name"]):
        try:
            name = str(item.info.get("name") or "").lower()
            if name in names:
                found.append(name)
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            continue
    return sorted(set(found))


def purge_browser_caches(confirmed: bool = False) -> dict[str, Any]:
    preview = browser_cache_preview()
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "preview": preview, "message": "Confirme a limpeza após revisar a prévia."}
    active = _browser_running()
    if active:
        return {"ok": False, "running_browsers": active, "message": "Feche os navegadores listados antes de limpar apenas seus caches."}
    removed = []
    for name, path in _cache_targets():
        try:
            shutil.rmtree(path)
            removed.append(name)
        except OSError:
            continue
    return {"ok": True, "removed": removed, "preview": preview, "message": "Caches removidos após confirmação; nenhum histórico, cookie, senha ou log de chat foi apagado."}


def resource_candidates(limit: Any = 8) -> dict[str, Any]:
    try:
        count = min(20, max(1, int(limit)))
    except (TypeError, ValueError):
        count = 8
    candidates = []
    for item in psutil.process_iter(["pid", "name", "memory_info", "status"]):
        try:
            name = str(item.info.get("name") or "")
            if name.lower() not in _KNOWN_LAUNCHERS:
                continue
            memory = int(getattr(item.info.get("memory_info"), "rss", 0) or 0)
            candidates.append({"pid": int(item.info["pid"]), "name": name, "memory_bytes": memory, "status": str(item.info.get("status") or "")})
        except (psutil.AccessDenied, psutil.NoSuchProcess, TypeError, ValueError):
            continue
    candidates.sort(key=lambda item: item["memory_bytes"], reverse=True)
    return {"ok": True, "candidates": candidates[:count], "message": "Sugestões somente. O Rafael não encerrou nenhum processo; use a confirmação por processo para qualquer ação."}


def screen_dashboard_payload() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    return {
        "ok": True,
        "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
        "memory_percent": round(float(memory.percent), 1),
        "water_reminder": "Beba água e movimente-se um pouco quando retornar.",
        "message": "Painel minimalista pronto para exibição local; não altera brilho, bloqueio ou configurações de tela.",
    }


def classify_email_subjects(subjects: Any) -> dict[str, Any]:
    """Classify user-provided subjects locally; no inbox is accessed here."""
    if not isinstance(subjects, list):
        return {"ok": False, "message": "Envie uma lista de assuntos para classificação local."}
    groups: dict[str, list[str]] = {"urgente": [], "financeiro": [], "estudo_trabalho": [], "pessoal": [], "outros": []}
    for raw in subjects[:100]:
        subject = " ".join(str(raw).split())[:300]
        lower = subject.lower()
        if any(token in lower for token in ("urgente", "ação necessária", "action required", "prazo", "vencimento")):
            group = "urgente"
        elif any(token in lower for token in ("fatura", "pagamento", "boleto", "invoice", "compra")):
            group = "financeiro"
        elif any(token in lower for token in ("aula", "curso", "trabalho", "reunião", "projeto", "atividade")):
            group = "estudo_trabalho"
        elif any(token in lower for token in ("família", "aniversário", "convite", "pessoal")):
            group = "pessoal"
        else:
            group = "outros"
        groups[group].append(subject)
    return {"ok": True, "groups": groups, "inbox_accessed": False, "drafts_created": False, "message": "Classificação local concluída. Acesso à caixa de e-mail e criação de rascunhos exigem uma integração separada e autorização."}


def idle_automation_control(action: str = "status", confirmed: bool = False, roots: Any = None,
                            idle_threshold_seconds: Any = None, settings: Any = None) -> dict[str, Any]:
    action = str(action or "status").strip().lower()
    if action == "status":
        state = load_state()
        return {"ok": True, "state": state, "windows_idle_available": _windows_idle_seconds() is not None}
    if action not in {"start", "stop", "configure"}:
        return {"ok": False, "message": "Ação inválida: use status, start, stop ou configure."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de alterar a automação persistente de inatividade."}
    state = load_state()
    if action == "start":
        state["enabled"] = True
    elif action == "stop":
        state["enabled"] = False
    else:
        if roots is not None:
            if not isinstance(roots, list):
                return {"ok": False, "message": "As pastas devem ser fornecidas como uma lista."}
            configured = []
            for item in roots[:_MAX_ROOTS]:
                clean = _valid_root(item)
                if clean and clean not in configured:
                    configured.append(clean)
            state["duplicate_roots"] = configured
        if idle_threshold_seconds is not None:
            try:
                state["idle_threshold_seconds"] = min(14400, max(300, int(idle_threshold_seconds)))
            except (TypeError, ValueError):
                return {"ok": False, "message": "O limite de inatividade deve ficar entre 300 e 14400 segundos."}
        if isinstance(settings, dict):
            for key in ("auto_duplicate_audit", "daily_report", "screen_dashboard"):
                if key in settings:
                    state[key] = bool(settings[key])
    return {"ok": True, "state": _save_state(state)}


def run_idle_cycle(emit_alert: Callable[[str, str, dict[str, Any] | None], Any]) -> dict[str, Any]:
    """Run one light cycle from the existing Sentinela worker."""
    state = load_state()
    if not state["enabled"]:
        return {"ok": True, "active": False}
    now = time.time()
    idle_seconds = _windows_idle_seconds()
    _update_usage(state, _foreground_app(), now)
    if idle_seconds is None or idle_seconds < state["idle_threshold_seconds"]:
        _save_state(state)
        return {"ok": True, "active": False, "idle_seconds": idle_seconds}
    results: dict[str, Any] = {"ok": True, "active": True, "idle_seconds": round(idle_seconds, 1)}
    local_hour = time.localtime(now).tm_hour
    if state["daily_report"] and local_hour >= 17:
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        if state["last_report_day"] != today:
            report = generate_daily_report()
            state["last_report_day"] = today
            emit_alert("daily_report", "Relatório local do dia preparado para sua volta.", {"path": report.get("path", "")})
            results["daily_report"] = report
    if state["screen_dashboard"] and now - state["last_dashboard_at"] >= 1800:
        dashboard = screen_dashboard_payload()
        state["last_dashboard_at"] = now
        emit_alert("screen_dashboard", "O painel minimalista de descanso está pronto para exibição quando o Rafael estiver aberto.", dashboard)
        results["dashboard"] = dashboard
    if state["auto_duplicate_audit"] and state["duplicate_roots"] and idle_seconds >= state["idle_threshold_seconds"] * 2:
        if now - state["last_duplicate_scan_at"] >= 86400:
            audit = audit_duplicate_files()
            state["last_duplicate_scan_at"] = now
            emit_alert("duplicates", "Auditoria local de arquivos duplicados concluída; nenhum arquivo foi apagado.", {"groups": len(audit.get("groups", []))})
            results["duplicates"] = audit
    cpu = psutil.cpu_percent(interval=None)
    if cpu >= 85.0 and now - state["last_security_alert_at"] >= 300:
        candidates = resource_candidates(5)
        state["last_security_alert_at"] = now
        emit_alert("idle_security", "CPU elevada durante inatividade. Revise os processos sugeridos; nenhum processo foi encerrado.", {"cpu_percent": cpu, "candidates": candidates["candidates"]})
        results["security"] = {"cpu_percent": cpu, "candidates": candidates["candidates"]}
    _save_state(state)
    return results
