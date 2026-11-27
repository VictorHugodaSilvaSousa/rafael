"""Rafael Super Agent: orchestration, memory, validation and recovery.

This module is intentionally lightweight. It does not spawn a permanent worker,
run arbitrary shell commands, or manipulate protected resources without explicit
confirmation. Heavy capabilities are delegated to existing Rafael actions.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "memory" / "super_agent"
STATE.mkdir(parents=True, exist_ok=True)

CAPABILITIES = {
    "context_fusion_engine", "task_planner_agent", "intent_router_pro", "conversation_state_manager",
    "voice_recovery_controller", "voice_command_priority", "adaptive_voice_buffer", "voice_activity_gate",
    "universal_file_intelligence", "document_comparison_engine", "spreadsheet_intelligence",
    "academic_engagement_engine", "data_quality_guardian", "project_indexer", "root_cause_debugger",
    "safe_refactor_engine", "test_repair_loop", "dependency_conflict_resolver", "dependency_guardian",
    "desktop_task_agent", "visual_ui_locator", "action_verifier", "deep_research_agent",
    "source_quality_ranker", "web_task_executor", "report_factory", "dashboard_builder",
    "powerbi_data_prep", "sql_data_analyst", "proactive_task_monitor", "background_task_queue",
    "resource_aware_scheduler", "automatic_rollback_manager", "permission_guardian", "action_audit_log",
    "safe_mode_recovery", "parallel_reasoning_orchestrator", "task_state_graph", "dependency_graph_executor",
    "self_critic_validator", "conflict_resolution_engine", "automatic_task_resume", "result_quality_guardian",
    "adaptive_strategy_engine", "smart_clipboard_memory", "screen_context_reasoner", "error_screen_diagnostician",
    "automatic_test_generator", "benchmark_optimizer", "project_health_score", "universal_search_engine",
    "knowledge_indexer", "document_qa_engine", "table_relationship_analyzer", "excel_formula_guardian",
    "spreadsheet_auto_formatter", "excel_duplicate_detector", "academic_alert_engine", "academic_trend_analyzer",
    "student_followup_generator", "pdf_table_extractor_pro", "ocr_document_pipeline", "batch_document_processor",
    "smart_file_watcher", "browser_session_manager", "web_form_agent", "web_change_monitor", "calendar_intelligence",
    "smart_reminder_engine", "meeting_assistant", "automatic_minutes_generator", "voice_noise_reducer",
    "voice_echo_guard", "voice_command_confirmation", "hardware_inventory", "driver_health_monitor",
    "network_diagnostics_agent", "network_recovery_agent", "usb_device_manager", "camera_health_monitor",
    "audio_device_manager", "arduino_workbench_manager", "iot_automation_scene", "minecraft_project_builder",
    "minecraft_asset_pipeline", "minecraft_content_generator", "transactional_action_engine", "rafael_safe_recovery",
}

SAFE_COMMANDS = {
    "python -m compileall": ["python", "-m", "compileall"],
    "pytest": ["pytest", "-q"],
    "git status": ["git", "status", "--short"],
    "git diff --stat": ["git", "diff", "--stat"],
}

@dataclass
class Step:
    id: str
    kind: str
    description: str
    depends_on: list[str]
    status: str = "pending"
    result: dict[str, Any] | None = None

@dataclass
class Plan:
    task_id: str
    goal: str
    steps: list[Step]
    created_at: float


def _now() -> float:
    return time.time()


def _path(name: str) -> Path:
    return STATE / name


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _audit(event: str, **data: Any) -> None:
    with _path("audit.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": _now(), "event": event, **data}, ensure_ascii=False) + "\n")


def _task_file(task_id: str) -> Path:
    return _path("tasks") / f"{task_id}.json"


def _slug(text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:10]
    return f"task-{int(_now()*1000)}-{digest}"


def available_capabilities() -> dict[str, Any]:
    return {"ok": True, "count": len(CAPABILITIES), "capabilities": sorted(CAPABILITIES)}


def _infer_steps(goal: str) -> list[Step]:
    t = " ".join((goal or "").lower().split())
    steps: list[Step] = [Step("understand", "reason", "Entender objetivo e restrições", [])]
    def add(sid: str, kind: str, desc: str, deps: list[str]):
        steps.append(Step(sid, kind, desc, deps))
    if any(k in t for k in ("pdf", "arquivo", "documento", "rar", "zip", "excel", "planilha")):
        add("inspect_files", "files", "Classificar arquivos e fontes", ["understand"])
        add("extract", "files", "Extrair e normalizar conteúdo", ["inspect_files"])
    if any(k in t for k in ("aluno", "alunos", "atividade", "acesso", "tds", "suap")):
        dep = ["extract"] if any(s.id == "extract" for s in steps) else ["understand"]
        add("academic", "academic", "Cruzar lista oficial, acesso e atividades", dep)
    if any(k in t for k in ("codigo", "código", "bug", "erro", "refator", "projeto", "teste")):
        add("index_code", "code", "Indexar base e dependências", ["understand"])
        add("diagnose", "code", "Diagnosticar causa e impacto", ["index_code"])
        add("verify_tests", "test", "Executar testes seguros", ["diagnose"])
    if any(k in t for k in ("pesquisa", "pesquisar", "fontes", "internet", "web")):
        add("research", "research", "Pesquisar e classificar fontes", ["understand"])
    if any(k in t for k in ("planilha", "excel", "dashboard", "power bi")):
        dep = ["academic"] if any(s.id == "academic" for s in steps) else ["extract"] if any(s.id == "extract" for s in steps) else ["understand"]
        add("artifact", "artifact", "Gerar/validar artefato tabular", dep)
    if any(k in t for k in ("chrome", "clique", "clicar", "abra", "abrir", "site", "navegador")):
        add("desktop", "desktop", "Planejar automação de desktop", ["understand"])
        add("verify_action", "verify", "Verificar resultado da ação", ["desktop"])
    add("validate", "validate", "Validar consistência e evidências", [s.id for s in steps if s.id != "validate"])
    return steps


def _dag_levels(steps: list[Step]) -> list[list[str]]:
    """Return topological execution levels; raise on cycles/unknown deps."""
    ids={s.id for s in steps}
    if any(dep not in ids for s in steps for dep in s.depends_on):
        raise ValueError("DAG possui dependência desconhecida.")
    remaining={s.id:set(s.depends_on) for s in steps}
    levels=[]
    while remaining:
        ready=sorted([sid for sid,deps in remaining.items() if not deps])
        if not ready:
            raise ValueError("DAG possui ciclo ou dependência impossível.")
        levels.append(ready)
        for sid in ready: remaining.pop(sid,None)
        for deps in remaining.values(): deps.difference_update(ready)
    return levels


def plan_task(goal: str) -> dict[str, Any]:
    task_id = _slug(goal)
    plan = Plan(task_id, goal, _infer_steps(goal), _now())
    levels = _dag_levels(plan.steps)
    payload = {"task_id": task_id, "goal": goal, "steps": [asdict(s) for s in plan.steps], "created_at": plan.created_at, "dag_levels": levels}
    _write_json(_task_file(task_id), payload)
    _audit("plan_created", task_id=task_id, steps=len(plan.steps), dag_levels=len(levels))
    return {"ok": True, "task_id": task_id, "goal": goal, "steps": [asdict(s) for s in plan.steps], "dag_levels": levels}


def _resource_policy() -> dict[str, Any]:
    try:
        import psutil
        cpu = float(psutil.cpu_percent(interval=None))
        mem = float(psutil.virtual_memory().percent)
    except Exception:
        cpu, mem = 50.0, 50.0
    if max(cpu, mem) >= 90:
        workers = 1
    elif max(cpu, mem) >= 75:
        workers = 2
    else:
        workers = 4
    return {"cpu": round(cpu, 1), "memory": round(mem, 1), "max_workers": workers}


def _safe_run(command: list[str], cwd: str | None = None, timeout: int = 60) -> dict[str, Any]:
    started = time.monotonic()
    try:
        completed = subprocess.run(command, cwd=cwd or str(ROOT), capture_output=True, text=True, timeout=timeout)
        return {"ok": completed.returncode == 0, "returncode": completed.returncode,
                "stdout": completed.stdout[-6000:], "stderr": completed.stderr[-6000:],
                "elapsed": round(time.monotonic() - started, 3)}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": type(exc).__name__, "message": str(exc), "elapsed": round(time.monotonic()-started,3)}


def _execute_step(step: Step, plan: dict[str, Any], player: Any = None) -> dict[str, Any]:
    kind = step.kind
    goal = plan["goal"]
    if kind == "reason":
        return {"ok": True, "summary": "objetivo recebido", "goal": goal}
    if kind == "files":
        paths = []
        try: paths = list(getattr(player, "current_files", []) or [])
        except Exception: pass
        return {"ok": True, "files": paths, "count": len(paths), "capability": "universal_file_intelligence"}
    if kind == "academic":
        try:
            from actions.student_activity_audit import student_activity_audit
            return student_activity_audit(parameters={"action": "audit"}, player=player)
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__, "message": str(exc)}
    if kind == "code":
        try:
            from actions.agent_orchestrator import index_project, diagnose_bug
            return {"ok": True, "capability": "project_indexer", "project_index": index_project(str(ROOT)), "diagnostic": diagnose_bug(goal, str(ROOT))}
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__, "message": str(exc)}
    if kind == "test":
        return _safe_run(SAFE_COMMANDS["python -m compileall"], str(ROOT), 60)
    if kind == "research":
        try:
            from actions.research_dossier import research_dossier
            return research_dossier(parameters={"action": "status"}, player=player)
        except Exception as exc:
            return {"ok": False, "message": str(exc)}
    if kind == "artifact":
        return {"ok": True, "status": "artifact_planning", "capability": "report_factory", "note": "geração final deve usar a ferramenta especializada apropriada"}
    if kind == "desktop":
        return {"ok": True, "status": "desktop_plan_ready", "capability": "desktop_task_agent", "confirmation_required": True}
    if kind == "verify":
        return {"ok": True, "status": "verification_required", "capability": "action_verifier"}
    if kind == "validate":
        results = plan.get("results", {})
        failed = [k for k, v in results.items() if isinstance(v, dict) and v.get("ok") is False]
        return {"ok": not failed, "failed_steps": failed, "checked_steps": len(results)}
    return {"ok": False, "message": f"kind desconhecido: {kind}"}


def execute_task(task_id: str, player: Any = None) -> dict[str, Any]:
    p = _task_file(task_id)
    if not p.exists():
        return {"ok": False, "message": "Tarefa não encontrada."}
    plan = json.loads(p.read_text(encoding="utf-8"))
    steps = [Step(**s) for s in plan.get("steps", [])]
    results: dict[str, Any] = plan.get("results", {})
    try:
        levels = _dag_levels(steps)
    except ValueError as exc:
        return {"ok": False, "message": str(exc), "results": results}
    workers = _resource_policy()["max_workers"]
    started = time.monotonic()
    completed = set(results)
    while len(completed) < len(steps):
        ready = [s for s in steps if s.id not in completed and all(d in completed for d in s.depends_on)]
        if not ready:
            return {"ok": False, "message": "Dependências impossíveis ou ciclo detectado.", "results": results}
        # Only independent read/analysis steps are concurrent. Validation runs last.
        parallel_ready = [s for s in ready if s.kind in {"files", "research", "code", "academic"}]
        serial_ready = [s for s in ready if s not in parallel_ready]
        if parallel_ready:
            with ThreadPoolExecutor(max_workers=min(workers, len(parallel_ready)), thread_name_prefix="rafael-super") as pool:
                futures = {pool.submit(_execute_step, s, plan, player): s for s in parallel_ready}
                for future in as_completed(futures):
                    s = futures[future]
                    try: results[s.id] = future.result()
                    except Exception as exc: results[s.id] = {"ok": False, "error": type(exc).__name__, "message": str(exc)}
                    completed.add(s.id)
        for s in serial_ready:
            try: results[s.id] = _execute_step(s, {**plan, "results": results}, player)
            except Exception as exc: results[s.id] = {"ok": False, "error": type(exc).__name__, "message": str(exc)}
            completed.add(s.id)
        if len(completed) > len(steps): break
    plan["results"] = results
    plan["finished_at"] = _now()
    plan["elapsed"] = round(_now() - started, 3)
    ok = all(bool(v.get("ok")) for v in results.values() if isinstance(v, dict))
    plan["status"] = "completed" if ok else "completed_with_errors"
    _write_json(p, plan)
    _audit("task_completed", task_id=task_id, ok=ok, elapsed=plan["elapsed"])
    return {"ok": ok, "task_id": task_id, "workers": workers, "status": plan["status"], "dag_levels": levels, "results": results}


def task_status(task_id: str) -> dict[str, Any]:
    p = _task_file(task_id)
    if not p.exists(): return {"ok": False, "message": "Tarefa não encontrada."}
    data = json.loads(p.read_text(encoding="utf-8"))
    data.setdefault("status", "planned")
    return {"ok": True, **data}


def health() -> dict[str, Any]:
    resource = _resource_policy()
    checks = {
        "state_dir": STATE.is_dir(),
        "python": shutil.which("python") is not None,
        "git": shutil.which("git") is not None,
        "pytest": shutil.which("pytest") is not None,
    }
    return {"ok": all(checks.values()), "resources": resource, "checks": checks}


def safe_recovery(reason: str = "", confirmed: bool = False) -> dict[str, Any]:
    # Recovery is limited to clearing transient task locks; no file/code rollback is automatic.
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Recuperação com alteração de estado exige confirmed=true."}
    locks = list((STATE / "locks").glob("*.lock")) if (STATE / "locks").exists() else []
    for lock in locks:
        try: lock.unlink()
        except OSError: pass
    _audit("safe_recovery", reason=reason[:300], cleared_locks=len(locks))
    return {"ok": True, "cleared_locks": len(locks)}


def remember(key: str, value: Any) -> dict[str, Any]:
    if not key.strip(): return {"ok": False, "message": "key vazia"}
    data_path = _path("memory.json")
    try: data = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    except Exception: data = {}
    data[key.strip()[:120]] = value
    _write_json(data_path, data)
    return {"ok": True, "key": key.strip()[:120]}


def recall(key: str = "") -> dict[str, Any]:
    data_path = _path("memory.json")
    try: data = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    except Exception: data = {}
    if key.strip(): return {"ok": True, "key": key, "value": data.get(key)}
    return {"ok": True, "count": len(data), "memory": data}


def route(action: str, params: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = params or {}
    a = action.strip().lower()
    if a in {"capabilities", "list"}: return available_capabilities()
    if a in {"plan", "plan_task"}: return plan_task(str(p.get("goal", "")))
    if a in {"execute", "execute_task", "run"}: return execute_task(str(p.get("task_id", "")), player)
    if a in {"status", "task_status"}: return task_status(str(p.get("task_id", ""))) if p.get("task_id") else health()
    if a == "health": return health()
    if a == "recover": return safe_recovery(str(p.get("reason", "")), bool(p.get("confirmed", False)))
    if a == "remember": return remember(str(p.get("key", "")), p.get("value"))
    if a == "recall": return recall(str(p.get("key", "")))
    if a == "resource_policy": return _resource_policy()
    return {"ok": False, "message": f"Ação desconhecida: {action}"}


def super_agent(parameters: dict[str, Any] | None = None, player: Any = None, **_: Any) -> dict[str, Any]:
    p = parameters or {}
    return route(str(p.get("action", "status")), p, player)
