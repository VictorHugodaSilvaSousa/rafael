"""Camada operacional v2 do Rafael.

Implementa os componentes de confiabilidade, contexto, memória, indexação,
validação e governança como operações pequenas e independentes. Nenhuma
operação executa shell arbitrário ou modifica arquivos sem confirmação.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "memory" / "rafael_engine_v2"
INDEX_DIR = STATE / "indexes"
SNAPSHOT_DIR = STATE / "snapshots"
STATE.mkdir(parents=True, exist_ok=True)
INDEX_DIR.mkdir(parents=True, exist_ok=True)
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

CAPABILITIES = {
    "reliable_execution_engine", "self_healing_runtime", "voice_command_gateway",
    "audio_priority_scheduler", "universal_context_engine", "persistent_project_brain",
    "incremental_indexer", "semantic_code_graph", "automatic_regression_guard",
    "safe_patch_engine", "file_understanding_pipeline", "academic_intelligence_v2",
    "data_lineage_tracker", "confidence_engine", "multi_model_router",
    "model_failover_manager", "adaptive_learning_v2", "tool_cost_optimizer",
    "skill_composer", "skill_test_generator", "skill_sandbox", "permission_matrix",
    "observability_dashboard", "automatic_incident_reporter",
    "project_snapshot_manager", "document_qa_engine", "batch_document_processor",
    "response_latency_guard", "llm_health", "adaptive_runtime_budget",
}

VOICE_PRIORITY = {"voice": 100, "command": 90, "hud": 80, "task": 60, "index": 20}

COMMANDS = {
    "abra o google chrome": {"intent": "desktop", "action": "open", "target": "chrome"},
    "abra o chrome": {"intent": "desktop", "action": "open", "target": "chrome"},
    "volte a me ouvir": {"intent": "voice", "action": "rearm"},
    "me escute": {"intent": "voice", "action": "rearm"},
    "pode me ouvir agora": {"intent": "voice", "action": "rearm"},
    "fique em silêncio": {"intent": "voice", "action": "silence"},
    "pare": {"intent": "control", "action": "stop"},
    "cancele": {"intent": "control", "action": "cancel"},
}


def _json_write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _json_read(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _audit(event: str, **payload: Any) -> None:
    with (STATE / "audit.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": time.time(), "event": event, **payload}, ensure_ascii=False) + "\n")


def reliable_execution(action: str, result: Any, expected: str = "") -> dict[str, Any]:
    ok = result is not None and not (isinstance(result, dict) and result.get("ok") is False)
    return {"ok": ok, "action": action, "verified": ok, "expected": expected, "next": "continue" if ok else "recover"}


def self_healing_runtime(component: str, action: str = "status") -> dict[str, Any]:
    allowed = {"status", "reset_transient", "quarantine"}
    if action not in allowed:
        return {"ok": False, "message": "Ação inválida."}
    state_path = STATE / "runtime.json"
    state = _json_read(state_path, {})
    if action == "reset_transient":
        state.pop(component, None)
        _json_write(state_path, state)
    elif action == "quarantine":
        state[component] = {"status": "quarantined", "updated_at": time.time()}
        _json_write(state_path, state)
    return {"ok": True, "component": component, "state": state.get(component, {"status": "healthy_or_unknown"})}


def voice_command_gateway(text: str) -> dict[str, Any]:
    normalized = " ".join((text or "").lower().strip().split())
    for phrase, command in sorted(COMMANDS.items(), key=lambda x: -len(x[0])):
        if phrase in normalized:
            return {"ok": True, "matched": phrase, **command}
    return {"ok": False, "matched": None}


def audio_priority_scheduler(load: float = 0.0, voice_active: bool = True) -> dict[str, Any]:
    load = max(0.0, min(100.0, float(load)))
    levels = dict(VOICE_PRIORITY)
    if load >= 90:
        levels["index"] = 0
        levels["task"] = 20
    elif load >= 75:
        levels["index"] = 5
        levels["task"] = 40
    if voice_active:
        levels["voice"] = 110
    return {"ok": True, "priorities": levels, "load": load}


def universal_context_engine(player: Any = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    context = {"timestamp": time.time(), "files": [], "ui": {}, "memory": {}}
    try:
        context["files"] = [str(p) for p in (getattr(player, "current_files", []) or [])]
        context["ui"] = {"muted": bool(getattr(getattr(player, "ui", None), "muted", False))}
    except Exception:
        pass
    if extra:
        context["extra"] = extra
    _json_write(STATE / "latest_context.json", context)
    return {"ok": True, "context": context}


def persistent_project_brain(project_dir: str, action: str = "status", note: str = "") -> dict[str, Any]:
    path = Path(project_dir or ROOT).resolve()
    key = hashlib.sha1(str(path).encode()).hexdigest()[:12]
    memory_path = STATE / "projects" / f"{key}.json"
    data = _json_read(memory_path, {"project": str(path), "notes": [], "updated_at": None})
    if action == "remember":
        if note:
            data["notes"].append(note[:2000])
            data["notes"] = data["notes"][-100:]
        data["updated_at"] = time.time()
        _json_write(memory_path, data)
    elif action != "status":
        return {"ok": False, "message": "Use status ou remember."}
    return {"ok": True, "memory": data}


def incremental_indexer(project_dir: str, max_files: int = 4000) -> dict[str, Any]:
    root = Path(project_dir or ROOT).resolve()
    if not root.is_dir():
        return {"ok": False, "message": "Diretório inexistente."}
    key = hashlib.sha1(str(root).encode()).hexdigest()[:12]
    path = INDEX_DIR / f"{key}.json"
    old = _json_read(path, {})
    files: dict[str, str] = {}
    changed: list[str] = []
    ignored = {".git", ".venv", "venv", "__pycache__", "node_modules", ".mypy_cache"}
    count = 0
    for p in root.rglob("*"):
        if count >= max_files:
            break
        if not p.is_file() or any(part in ignored for part in p.parts):
            continue
        try:
            if p.stat().st_size > 2_000_000:
                continue
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            rel = str(p.relative_to(root))
            files[rel] = digest
            if old.get("files", {}).get(rel) != digest:
                changed.append(rel)
            count += 1
        except OSError:
            continue
    removed = sorted(set(old.get("files", {})) - set(files))
    index = {"root": str(root), "updated_at": time.time(), "files": files}
    _json_write(path, index)
    return {"ok": True, "indexed": len(files), "changed": changed, "removed": removed, "index": str(path)}


def semantic_code_graph(project_dir: str, symbol: str = "") -> dict[str, Any]:
    root = Path(project_dir or ROOT).resolve()
    edges: list[dict[str, str]] = []
    patterns = [re.compile(r"(?:from|import)\s+([A-Za-z_][\w.]*)"), re.compile(r"class\s+([A-Za-z_]\w*)"), re.compile(r"def\s+([A-Za-z_]\w*)")]
    for p in root.rglob("*.py"):
        if any(part in {".git", ".venv", "venv", "__pycache__"} for part in p.parts):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")[:600_000]
        except OSError:
            continue
        for pattern in patterns[:1]:
            for match in pattern.finditer(text):
                target = match.group(1)
                if not symbol or symbol.lower() in target.lower():
                    edges.append({"file": str(p.relative_to(root)), "relation": "imports", "target": target})
    return {"ok": True, "root": str(root), "matches": edges[:500]}


def automatic_regression_guard(project_dir: str, command: str = "compileall") -> dict[str, Any]:
    root = Path(project_dir or ROOT).resolve()
    if command == "compileall":
        argv = [os.fspath(os.environ.get("PYTHON", "python")), "-m", "compileall", "-q", str(root)]
    elif command == "pytest":
        argv = [os.fspath(os.environ.get("PYTHON", "python")), "-m", "pytest", "-q"]
    else:
        return {"ok": False, "message": "Comando de regressão não permitido."}
    try:
        cp = subprocess.run(argv, cwd=root, capture_output=True, text=True, timeout=120)
        return {"ok": cp.returncode == 0, "returncode": cp.returncode, "stdout": cp.stdout[-6000:], "stderr": cp.stderr[-6000:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": type(exc).__name__, "message": str(exc)}


def safe_patch_engine(path: str, content: str, confirmed: bool = False) -> dict[str, Any]:
    target = Path(path).resolve()
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de modificar o arquivo."}
    if not target.is_file():
        return {"ok": False, "message": "Arquivo inexistente."}
    try:
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        backup = SNAPSHOT_DIR / f"{hashlib.sha1(str(target).encode()).hexdigest()[:12]}-{int(time.time())}.bak"
        backup.write_bytes(target.read_bytes())
        target.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(target), "backup": str(backup)}
    except OSError as exc:
        return {"ok": False, "error": type(exc).__name__, "message": str(exc)}


def file_understanding_pipeline(path: str) -> dict[str, Any]:
    p = Path(path).resolve()
    ext = p.suffix.lower()
    categories = {
        ".pdf": "pdf", ".docx": "document", ".xlsx": "spreadsheet", ".xls": "spreadsheet",
        ".csv": "table", ".json": "data", ".xml": "data", ".pptx": "presentation",
        ".png": "image", ".jpg": "image", ".jpeg": "image", ".zip": "archive", ".rar": "archive",
        ".7z": "archive", ".py": "code", ".js": "code", ".ts": "code", ".java": "code", ".kt": "code", ".sql": "code",
    }
    return {"ok": p.is_file(), "path": str(p), "exists": p.exists(), "extension": ext, "type": categories.get(ext, "unknown")}


def academic_intelligence_v2(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    try:
        from actions.student_activity_audit import student_activity_audit
        return student_activity_audit(parameters=parameters or {"action": "audit"}, player=player)
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "message": str(exc)}


def data_lineage_tracker(dataset: str, source: str, fields: list[str] | None = None) -> dict[str, Any]:
    record = {"dataset": dataset, "source": source, "fields": fields or [], "updated_at": time.time()}
    _json_write(STATE / "lineage" / (hashlib.sha1(dataset.encode()).hexdigest()[:12] + ".json"), record)
    return {"ok": True, **record}


def confidence_engine(value: Any, evidence: int = 0, conflicts: int = 0, completeness: float = 1.0) -> dict[str, Any]:
    score = 0.5 + min(0.4, max(0, evidence) * 0.05) + min(0.1, max(0.0, float(completeness)) * 0.1) - min(0.5, max(0, conflicts) * 0.15)
    score = max(0.0, min(1.0, score))
    return {"ok": True, "value": value, "confidence": round(score, 3), "label": "alta" if score >= 0.8 else "média" if score >= 0.55 else "baixa"}


def multi_model_router(task: str) -> dict[str, Any]:
    text = (task or "").lower()
    if any(x in text for x in ("voz", "áudio", "microfone")):
        route = "live_fast"
    elif any(x in text for x in ("código", "bug", "refator", "programação")):
        route = "code_reasoning"
    elif any(x in text for x in ("pdf", "documento", "imagem", "ocr")):
        route = "vision_document"
    elif any(x in text for x in ("pesquisa", "fontes", "internet")):
        route = "research"
    else:
        route = "general_fast"
    return {"ok": True, "route": route}


def model_failover_manager(provider: str, action: str = "record_failure") -> dict[str, Any]:
    path = STATE / "model_failover.json"
    state = _json_read(path, {})
    item = state.get(provider, {"failures": 0, "disabled_until": 0})
    if action == "record_failure":
        item["failures"] += 1
        item["disabled_until"] = time.time() + min(300, 2 ** min(item["failures"], 8))
    elif action == "reset":
        item = {"failures": 0, "disabled_until": 0}
    elif action != "status":
        return {"ok": False, "message": "Ação inválida."}
    state[provider] = item
    _json_write(path, state)
    return {"ok": True, "provider": provider, "state": item, "available": time.time() >= item.get("disabled_until", 0)}


def adaptive_learning_v2(strategy: str, outcome: float) -> dict[str, Any]:
    path = STATE / "adaptive_learning.json"
    data = _json_read(path, {})
    s = data.get(strategy, {"count": 0, "score": 0.0})
    s["count"] += 1
    s["score"] += (float(outcome) - s["score"]) / s["count"]
    data[strategy] = s
    _json_write(path, data)
    return {"ok": True, "strategy": strategy, "stats": s}


def tool_cost_optimizer(task: str, cpu: float = 50, memory: float = 50) -> dict[str, Any]:
    heavy = any(x in (task or "").lower() for x in ("ocr", "vídeo", "opencv", "grande", "lote", "modelo"))
    constrained = max(float(cpu), float(memory)) >= 80
    return {"ok": True, "prefer_light": constrained, "allow_heavy": heavy and not constrained, "cpu": cpu, "memory": memory}


def skill_composer(name: str, skills: list[str]) -> dict[str, Any]:
    if not name or not skills:
        return {"ok": False, "message": "Nome e skills são obrigatórios."}
    payload = {"name": name, "skills": sorted(set(skills)), "created_at": time.time()}
    _json_write(STATE / "composed_skills" / f"{hashlib.sha1(name.encode()).hexdigest()[:12]}.json", payload)
    return {"ok": True, **payload}


def skill_test_generator(skill_name: str) -> dict[str, Any]:
    tests = [
        f"test_{skill_name}_available",
        f"test_{skill_name}_invalid_input",
        f"test_{skill_name}_failure_path",
        f"test_{skill_name}_idempotent_or_guarded",
    ]
    return {"ok": True, "skill": skill_name, "tests": tests}


def skill_sandbox(skill_name: str, action: str = "status") -> dict[str, Any]:
    path = STATE / "sandbox" / f"{hashlib.sha1(skill_name.encode()).hexdigest()[:12]}.json"
    data = _json_read(path, {"skill": skill_name, "state": "isolated"})
    if action == "isolate":
        data["state"] = "isolated"; _json_write(path, data)
    elif action == "approve":
        data["state"] = "approved"; _json_write(path, data)
    elif action != "status":
        return {"ok": False, "message": "Use status, isolate ou approve."}
    return {"ok": True, **data}


def permission_matrix(capability: str, action: str) -> dict[str, Any]:
    rules = {
        "read": {"read_file"},
        "write": {"read_file", "write_file"},
        "network": {"network"},
        "windows": {"windows_ui"},
        "hardware": {"serial"},
        "git": {"git_read", "git_write"},
    }
    normalized = action.lower().strip()
    allowed = normalized in rules and bool(rules[normalized])
    return {"ok": True, "capability": capability, "action": normalized, "allowed": allowed, "scope": sorted(rules.get(normalized, set()))}


def observability_dashboard() -> dict[str, Any]:
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
        disk = psutil.disk_usage(ROOT.anchor or "/").percent
    except Exception:
        cpu = mem = disk = None
    return {"ok": True, "resources": {"cpu": cpu, "memory": mem, "disk": disk}, "state_dir": str(STATE), "timestamp": time.time()}


def automatic_incident_reporter(component: str, error: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    incident = {"id": f"INC-{int(time.time()*1000)}", "component": component, "error": error[:5000], "context": context or {}, "created_at": time.time()}
    _json_write(STATE / "incidents" / f"{incident['id']}.json", incident)
    return {"ok": True, "incident": incident}


def project_snapshot_manager(project_dir: str, action: str = "status") -> dict[str, Any]:
    root = Path(project_dir or ROOT).resolve()
    if action == "status":
        snaps = sorted(SNAPSHOT_DIR.glob("*.bak"), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
        return {"ok": True, "snapshots": [str(p) for p in snaps]}
    return {"ok": False, "message": "Snapshots são criados pelo safe_patch_engine; use status para consultar."}


def document_qa_engine(question: str, context: str = "") -> dict[str, Any]:
    if not question.strip():
        return {"ok": False, "message": "Pergunta vazia."}
    q_terms = {t.lower() for t in re.findall(r"\w+", question) if len(t) > 3}
    lines = [line.strip() for line in context.splitlines() if line.strip()]
    ranked = sorted(lines, key=lambda line: sum(term in line.lower() for term in q_terms), reverse=True)
    return {"ok": True, "question": question, "evidence": ranked[:8]}


def response_latency_guard(task: str, elapsed_ms: float, cpu: float = 0.0, memory: float = 0.0) -> dict[str, Any]:
    """Classify response latency and suggest a cheap next action."""
    elapsed = max(0.0, float(elapsed_ms))
    load = max(float(cpu), float(memory))
    if elapsed <= 800:
        tier = "fast"
    elif elapsed <= 2000:
        tier = "normal"
    elif elapsed <= 5000:
        tier = "slow"
    else:
        tier = "very_slow"
    recommendations = []
    if tier in {"slow", "very_slow"}:
        recommendations.append("reduce_context")
        recommendations.append("prefer_local_fast_model")
    if load >= 80:
        recommendations.append("defer_background_tasks")
    if not recommendations:
        recommendations.append("keep_current_strategy")
    return {"ok": True, "task": str(task)[:200], "elapsed_ms": round(elapsed, 1), "tier": tier, "recommendations": recommendations}


def adaptive_runtime_budget(cpu: float = 0.0, memory: float = 0.0, voice_active: bool = True) -> dict[str, Any]:
    """Expose the same resource policy used by heavy orchestrated tasks."""
    try:
        from core.performance_runtime import adaptive_budget
        budget = adaptive_budget(cpu, memory, voice_active)
        return {"ok": True, **asdict(budget)}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "message": str(exc)[:300]}


def batch_document_processor(paths: list[str]) -> dict[str, Any]:
    results = [file_understanding_pipeline(p) for p in paths[:200]]
    return {"ok": True, "count": len(results), "results": results}


def dispatch(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action", "capabilities")).strip().lower()
    if action == "capabilities": return {"ok": True, "count": len(CAPABILITIES), "capabilities": sorted(CAPABILITIES)}
    if action == "voice": return voice_command_gateway(str(p.get("text", "")))
    if action == "priority": return audio_priority_scheduler(p.get("load", 0), bool(p.get("voice_active", True)))
    if action == "context": return universal_context_engine(player, p.get("extra"))
    if action == "project_brain": return persistent_project_brain(str(p.get("project_dir", "")), str(p.get("sub_action", "status")), str(p.get("note", "")))
    if action == "index": return incremental_indexer(str(p.get("project_dir", "")), int(p.get("max_files", 4000)))
    if action == "code_graph": return semantic_code_graph(str(p.get("project_dir", "")), str(p.get("symbol", "")))
    if action == "regression": return automatic_regression_guard(str(p.get("project_dir", "")), str(p.get("command", "compileall")))
    if action == "patch": return safe_patch_engine(str(p.get("path", "")), str(p.get("content", "")), bool(p.get("confirmed", False)))
    if action == "file": return file_understanding_pipeline(str(p.get("path", "")))
    if action == "academic": return academic_intelligence_v2(p, player)
    if action == "lineage": return data_lineage_tracker(str(p.get("dataset", "")), str(p.get("source", "")), p.get("fields") or [])
    if action == "confidence": return confidence_engine(p.get("value"), int(p.get("evidence", 0)), int(p.get("conflicts", 0)), float(p.get("completeness", 1)))
    if action == "model_route": return multi_model_router(str(p.get("task", "")))
    if action == "failover": return model_failover_manager(str(p.get("provider", "gemini")), str(p.get("sub_action", "record_failure")))
    if action == "learning": return adaptive_learning_v2(str(p.get("strategy", "")), float(p.get("outcome", 0)))
    if action == "optimizer": return tool_cost_optimizer(str(p.get("task", "")), p.get("cpu", 50), p.get("memory", 50))
    if action == "compose": return skill_composer(str(p.get("name", "")), p.get("skills") or [])
    if action == "skill_tests": return skill_test_generator(str(p.get("skill", "")))
    if action == "sandbox": return skill_sandbox(str(p.get("skill", "")), str(p.get("sub_action", "status")))
    if action == "permissions": return permission_matrix(str(p.get("capability", "")), str(p.get("permission", "read")))
    if action == "observability": return observability_dashboard()
    if action == "incident": return automatic_incident_reporter(str(p.get("component", "unknown")), str(p.get("error", "")), p.get("context"))
    if action == "snapshot": return project_snapshot_manager(str(p.get("project_dir", "")), str(p.get("sub_action", "status")))
    if action == "qa": return document_qa_engine(str(p.get("question", "")), str(p.get("context", "")))
    if action == "batch": return batch_document_processor(p.get("paths") or [])
    if action == "latency": return response_latency_guard(str(p.get("task", "")), float(p.get("elapsed_ms", 0)), float(p.get("cpu", 0)), float(p.get("memory", 0)))
    if action == "runtime_budget": return adaptive_runtime_budget(float(p.get("cpu", 0)), float(p.get("memory", 0)), bool(p.get("voice_active", True)))
    if action == "llm_health":
        try:
            from core.llm_client import llm_health
            return llm_health(float(p.get("timeout", 2.5)))
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__, "message": str(exc)[:300]}
    if action == "heal": return self_healing_runtime(str(p.get("component", "runtime")), str(p.get("sub_action", "status")))
    if action == "verify": return reliable_execution(str(p.get("operation", "")), p.get("result"), str(p.get("expected", "")))
    return {"ok": False, "message": f"Ação desconhecida: {action}"}


def rafael_engine_v2(parameters: dict[str, Any] | None = None, player: Any = None, **_: Any) -> dict[str, Any]:
    return dispatch(parameters, player)
