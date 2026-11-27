"""Orquestrador modular do Rafael.

Planeja tarefas, executa etapas independentes em paralelo de forma limitada e
mantém estado persistente. Operações pesadas continuam opt-in.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable

from core.adaptive_governor import register_decision, observe_user_feedback, settle_expired, penalize_latency, route_policy

CAPABILITIES = {
    "context_fusion_engine": "Combina contexto da conversa, arquivos, tela e memória.",
    "task_planner_agent": "Quebra pedidos complexos em etapas executáveis.",
    "intent_router_pro": "Classifica intenção e seleciona a capacidade adequada.",
    "conversation_state_manager": "Persiste estado mínimo da tarefa para retomada.",
    "voice_recovery_controller": "Monitora e recupera componentes de voz sem alterar PCM.",
    "voice_command_priority": "Prioriza comandos locais de voz críticos.",
    "adaptive_voice_buffer": "Calcula recomendações de buffer conforme a carga.",
    "voice_activity_gate": "Oferece gate de fala para reduzir processamento ocioso.",
    "universal_file_intelligence": "Classifica formatos e direciona ao parser correto.",
    "document_comparison_engine": "Compara arquivos e extrai diferenças relevantes.",
    "spreadsheet_intelligence": "Inspeciona estrutura, fórmulas e qualidade de planilhas.",
    "academic_engagement_engine": "Consolida acesso, atividade e progresso de alunos.",
    "data_quality_guardian": "Detecta duplicidades, nomes inválidos e campos inconsistentes.",
    "project_indexer": "Indexa arquivos, símbolos e dependências de um projeto.",
    "root_cause_debugger": "Localiza causas prováveis a partir de traceback/sintoma.",
    "safe_refactor_engine": "Planeja e aplica refatorações com backup e diff.",
    "test_repair_loop": "Executa testes limitados e repete após correções controladas.",
    "dependency_guardian": "Inspeciona dependências e atualizações de forma segura.",
    "desktop_task_agent": "Orquestra tarefas do Windows usando automação existente.",
    "visual_ui_locator": "Localiza elementos visualmente com screenshot/OpenCV.",
    "action_verifier": "Valida o resultado esperado após uma ação.",
    "deep_research_agent": "Organiza pesquisa profunda e consolidação de fontes.",
    "source_quality_ranker": "Classifica fontes por autoridade e aderência.",
    "web_task_executor": "Planeja etapas de navegação usando o navegador existente.",
    "report_factory": "Orquestra geração de relatórios e artefatos.",
    "dashboard_builder": "Prepara dados para dashboards e indicadores.",
    "powerbi_data_prep": "Prepara dados tabulares para uso no Power BI.",
    "sql_data_analyst": "Analisa SQL/PostgreSQL e resultados estruturados.",
    "proactive_task_monitor": "Registra tarefas monitoráveis sem worker permanente.",
    "background_task_queue": "Mantém fila persistente de tarefas locais.",
    "resource_aware_scheduler": "Decide quando executar tarefas com base em recursos.",
    "automatic_rollback_manager": "Restaura backups do orquestrador quando solicitado.",
    "permission_guardian": "Aplica políticas por capacidade e ação.",
    "action_audit_log": "Registra operações e resultados localmente.",
    "safe_mode_recovery": "Ativa modo reduzido após falhas repetidas.",
    "parallel_reasoning_orchestrator": "Executa etapas independentes em paralelo com limite adaptativo.",
    "task_state_graph": "Controla dependências, estado e retomada de tarefas compostas.",
    "dependency_graph_executor": "Executa DAG de tarefas respeitando dependências.",
    "self_critic_validator": "Valida resultados estruturados antes de concluir.",
    "conflict_resolution_engine": "Detecta conflitos básicos entre resultados de etapas.",
    "automatic_task_resume": "Retoma tarefas persistidas após reinício ou falha recuperável.",
    "result_quality_guardian": "Verifica presença mínima de resultado e erros antes da entrega.",
    "reinforcement_learning_engine": "Aprende com sucesso, falha e feedback explícito para melhorar a escolha de estratégias locais.",
    "implicit_reward_loop": "Aplica recompensa tardia por ausência de correção e penalidade por interrupção.",
    "latency_aware_router": "Penaliza rotas lentas e sinaliza fallback local quando persistem atrasos.",
}

_ALLOWED_TESTS = (
    ("compileall",),
    ("pytest",),
    ("python", "-m", "compileall"),
)

# Ações internas, puras/diagnósticas e seguras para execução paralela.
_PARALLEL_ACTIONS = {
    "capabilities", "plan", "context", "index_project", "diagnose_bug",
    "refactor_plan", "test", "resource_policy",
}

@dataclass
class TaskState:
    task_id: str
    goal: str
    steps: list[str]
    status: str = "planned"
    updated_at: float = 0.0


def _root() -> Path:
    return Path(__file__).resolve().parent.parent


def _state_dir() -> Path:
    p = _root() / "memory" / "orchestrator"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _audit(event: str, payload: dict[str, Any]) -> None:
    record = {"ts": time.time(), "event": event, **payload}
    with (_state_dir() / "audit.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def record_decision(route: str, decision: str = "default", metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    return register_decision(route, decision, metadata=metadata)


def reward_feedback(text: str, explicit: str | None = None) -> dict[str, Any]:
    result = observe_user_feedback(text, explicit=explicit)
    result["settled_after_expiry"] = settle_expired().get("settled", 0)
    return result


def apply_latency_feedback(route: str, elapsed_s: float) -> dict[str, Any]:
    return penalize_latency(route, elapsed_s, threshold_s=1.5)


def list_capabilities() -> dict[str, Any]:
    return {"ok": True, "count": len(CAPABILITIES), "capabilities": CAPABILITIES}


def _make_plan(goal: str) -> TaskState:
    text = (goal or "").lower()
    steps: list[str] = ["entender objetivo e fontes disponíveis"]
    if any(k in text for k in ("arquivo", "pdf", "excel", "planilha", "documento")):
        steps += ["localizar e classificar arquivos", "extrair e validar dados"]
    if any(k in text for k in ("aluno", "alunos", "atividade", "acesso")):
        steps += ["identificar lista oficial de alunos", "cruzar acesso e atividades", "validar inconsistências"]
    if any(k in text for k in ("código", "bug", "erro", "refator", "projeto")):
        steps += ["indexar base de código", "diagnosticar impacto", "propor alteração", "executar testes"]
    if any(k in text for k in ("pesquisa", "pesquisar", "fontes", "artigo")):
        steps += ["pesquisar fontes", "classificar fontes", "consolidar achados"]
    if any(k in text for k in ("planilha", "dashboard", "power bi")):
        steps += ["normalizar dados", "validar estrutura", "gerar artefato"]
    if any(k in text for k in ("várias", "varias", "simultâneo", "simultaneamente", "paralelo", "tudo")):
        steps += ["identificar etapas independentes", "executar em paralelo com limite adaptativo", "fundir resultados"]
    steps += ["validar resultado", "registrar execução"]
    task_id = f"task-{int(time.time()*1000)}"
    state = TaskState(task_id, goal, list(dict.fromkeys(steps)), updated_at=time.time())
    (_state_dir() / f"{task_id}.json").write_text(json.dumps(asdict(state), ensure_ascii=False, indent=2), encoding="utf-8")
    _audit("task_planned", asdict(state))
    return state


def plan(goal: str) -> dict[str, Any]:
    state = _make_plan(goal)
    return {"ok": True, **asdict(state)}


def fuse_context(player: Any = None) -> dict[str, Any]:
    files: list[str] = []
    try:
        files = list(getattr(player, "current_files", []) or [])
    except Exception:
        pass
    current_file = None
    try:
        current_file = getattr(player, "current_file", None)
    except Exception:
        pass
    context = {"files": files, "current_file": current_file, "source_count": len(files)}
    _audit("context_fused", context)
    return {"ok": True, **context}


def save_task_state(task_id: str, status: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    p = _state_dir() / f"{task_id}.json"
    if not p.exists():
        return {"ok": False, "message": "Task ID não encontrado."}
    data = json.loads(p.read_text(encoding="utf-8"))
    data.update(extra or {})
    data["status"] = status
    data["updated_at"] = time.time()
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    _audit("task_state_updated", {"task_id": task_id, "status": status})
    return {"ok": True, **data}


def index_project(project_dir: str) -> dict[str, Any]:
    root = Path(project_dir).expanduser().resolve() if project_dir else _root()
    if not root.is_dir():
        return {"ok": False, "message": "Projeto não encontrado."}
    ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
    files: list[str] = []
    symbols: list[str] = []
    symbol_re = re.compile(r"^(?:\s*)(?:class|def|async def|function)\s+([A-Za-z_]\w*)", re.M)
    for path in root.rglob("*"):
        if not path.is_file() or any(part in ignored for part in path.parts):
            continue
        if len(files) >= 5000:
            break
        rel = path.relative_to(root).as_posix()
        files.append(rel)
        if path.suffix.lower() in {".py", ".js", ".ts", ".tsx", ".java", ".kt", ".cs"}:
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
                symbols.extend(f"{rel}:{s}" for s in symbol_re.findall(text)[:200])
            except OSError:
                continue
    out = {"ok": True, "project": str(root), "files": files, "file_count": len(files), "symbols": symbols[:5000]}
    (_state_dir() / "project_index.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    _audit("project_indexed", {"project": str(root), "file_count": len(files)})
    return out


def diagnose_bug(error: str, project_dir: str = "") -> dict[str, Any]:
    root = Path(project_dir).expanduser().resolve() if project_dir else _root()
    text = error or ""
    files = re.findall(r'File "([^"]+)"', text)
    lines = re.findall(r"line\s+(\d+)", text, flags=re.I)
    suspects = []
    for f, line in zip(files, lines):
        p = Path(f)
        if not p.is_absolute():
            p = root / p
        suspects.append({"file": str(p), "line": int(line)})
    keywords = re.findall(r"(?:\b[A-Z][A-Za-z]+Error\b|\bTypeError\b|\bValueError\b|\bImportError\b|\bException\b)", text)
    result = {"ok": True, "root": str(root), "error_types": sorted(set(keywords)), "suspects": suspects, "next_steps": ["inspecionar o primeiro frame do traceback", "verificar entradas e tipos", "reproduzir com teste mínimo"]}
    _audit("bug_diagnosed", {"error_types": result["error_types"], "suspects": suspects})
    return result


def plan_refactor(files: list[str] | None = None, goal: str = "") -> dict[str, Any]:
    paths = files or []
    return {"ok": True, "goal": goal, "targets": paths, "steps": ["criar backup", "aplicar mudanças mínimas", "atualizar referências/imports", "rodar compileall/testes", "gerar diff"]}


def run_safe_test(command: str = "compileall", cwd: str = "") -> dict[str, Any]:
    parts = tuple(command.strip().split())
    if parts not in _ALLOWED_TESTS:
        return {"ok": False, "message": "Comando não permitido. Use compileall ou pytest."}
    workdir = Path(cwd).expanduser().resolve() if cwd else _root()
    if not workdir.is_dir():
        return {"ok": False, "message": "Diretório inválido."}
    start = time.monotonic()
    try:
        proc = subprocess.run(parts, cwd=workdir, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return {"ok": False, "timed_out": True, "message": "Teste excedeu 180 segundos."}
    result = {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": proc.stdout[-12000:], "stderr": proc.stderr[-12000:], "elapsed": round(time.monotonic()-start, 2)}
    _audit("test_run", {k: result[k] for k in ("ok", "returncode", "elapsed")})
    return result


def git_action(action: str, cwd: str = "", message: str = "", confirmed: bool = False) -> dict[str, Any]:
    if action not in {"status", "diff", "commit"}:
        return {"ok": False, "message": "Ação Git inválida."}
    if action == "commit" and not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Commit exige confirmed=true."}
    workdir = Path(cwd).expanduser().resolve() if cwd else _root()
    cmd = ["git", action]
    if action == "commit":
        cmd = ["git", "commit", "-am", message[:120] or "Rafael: atualização verificada"]
    try:
        proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=60)
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
    result = {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": proc.stdout[-8000:], "stderr": proc.stderr[-8000:]}
    _audit("git_action", {"action": action, "ok": result["ok"]})
    return result


def restore_last_backup(path: str, confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Rollback exige confirmed=true."}
    target = Path(path).expanduser().resolve()
    backup = target.with_suffix(target.suffix + ".rafael.bak")
    if not backup.exists():
        return {"ok": False, "message": "Backup .rafael.bak não encontrado."}
    target.write_bytes(backup.read_bytes())
    _audit("rollback", {"target": str(target)})
    return {"ok": True, "restored": str(target)}



def _learning_dir() -> Path:
    p = _root() / "memory" / "learning"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _learning_path() -> Path:
    return _learning_dir() / "policy.json"


def _load_learning() -> dict[str, Any]:
    path = _learning_path()
    if not path.exists():
        return {"version": 1, "actions": {}, "updated_at": time.time()}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("invalid policy")
        data.setdefault("version", 1)
        data.setdefault("actions", {})
        return data
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {"version": 1, "actions": {}, "updated_at": time.time()}


def _save_learning(data: dict[str, Any]) -> None:
    data["updated_at"] = time.time()
    tmp = _learning_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_learning_path())


def reinforcement_feedback(action: str, reward: float, context: str = "") -> dict[str, Any]:
    """Atualiza uma política local simples com feedback explícito.

    Não treina o modelo generativo. Mantém estatísticas por estratégia para o
    Rafael priorizar caminhos que funcionaram e evitar os que falharam.
    """
    action = str(action or "").strip().lower()[:80]
    if not action:
        return {"ok": False, "message": "Ação de aprendizado vazia."}
    try:
        reward = max(-1.0, min(1.0, float(reward)))
    except (TypeError, ValueError):
        return {"ok": False, "message": "Reward inválido. Use valor entre -1 e 1."}
    data = _load_learning()
    actions = data.setdefault("actions", {})
    stats = actions.setdefault(action, {"count": 0, "reward_sum": 0.0, "value": 0.0, "last_context": ""})
    alpha = 0.2
    stats["count"] = int(stats.get("count", 0)) + 1
    stats["reward_sum"] = float(stats.get("reward_sum", 0.0)) + reward
    old_value = float(stats.get("value", 0.0))
    stats["value"] = old_value + alpha * (reward - old_value)
    stats["last_context"] = " ".join(str(context or "").split())[:160]
    _save_learning(data)
    _audit("reinforcement_feedback", {"action": action, "reward": reward, "value": round(stats["value"], 4)})
    return {"ok": True, "action": action, "reward": reward, "value": round(stats["value"], 4), "count": stats["count"]}


def reinforcement_select(actions: list[str] | None = None, context: str = "") -> dict[str, Any]:
    """Escolhe uma estratégia pelo valor aprendido; exploração é pequena e determinística.

    A política local funciona como um bandit simples: a média exponencial de reward
    influencia a prioridade, sem treinamento pesado nem processo em segundo plano.
    """
    candidates = [str(x).strip().lower()[:80] for x in (actions or []) if str(x).strip()]
    candidates = list(dict.fromkeys(candidates))[:20]
    if not candidates:
        return {"ok": False, "message": "Nenhuma estratégia fornecida."}
    data = _load_learning()
    table = data.get("actions", {})
    scored = []
    for index, action in enumerate(candidates):
        stats = table.get(action, {})
        value = float(stats.get("value", 0.0))
        count = int(stats.get("count", 0))
        # Bônus pequeno para explorar estratégias nunca vistas, sem aleatoriedade.
        exploration = 0.08 if count == 0 else 0.0
        score = value + exploration - index * 1e-6
        scored.append((score, action, value, count))
    scored.sort(reverse=True)
    selected = scored[0]
    result = {
        "ok": True,
        "selected": selected[1],
        "score": round(selected[0], 4),
        "value": round(selected[2], 4),
        "count": selected[3],
        "candidates": [
            {"action": a, "score": round(score, 4), "value": round(value, 4), "count": count}
            for score, a, value, count in scored
        ],
    }
    _audit("reinforcement_select", {"selected": selected[1], "context": str(context)[:160]})
    return result


def reinforcement_status() -> dict[str, Any]:
    data = _load_learning()
    actions = data.get("actions", {})
    summary = []
    for action, stats in sorted(actions.items(), key=lambda item: float(item[1].get("value", 0.0)), reverse=True)[:20]:
        summary.append({
            "action": action,
            "value": round(float(stats.get("value", 0.0)), 4),
            "count": int(stats.get("count", 0)),
        })
    return {"ok": True, "count": len(actions), "actions": summary}


def reinforcement_reset(confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Limpar aprendizado exige confirmed=true."}
    _learning_path().write_text(json.dumps({"version": 1, "actions": {}, "updated_at": time.time()}, ensure_ascii=False, indent=2), encoding="utf-8")
    _audit("reinforcement_reset", {})
    return {"ok": True, "message": "Aprendizado local resetado."}


def resource_policy(cpu: float | None = None, memory: float | None = None) -> dict[str, Any]:
    cpu = 50.0 if cpu is None else float(cpu)
    memory = 50.0 if memory is None else float(memory)
    busy = max(cpu, memory) >= 80.0
    return {"ok": True, "defer_heavy_tasks": busy, "reason": "CPU/RAM >= 80%" if busy else "recursos disponíveis"}


def _dispatch_internal(action: str, params: dict[str, Any], player: Any = None) -> dict[str, Any]:
    return route(action, params, player)


def _adaptive_workers(requested: int | None = None) -> int:
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
    except Exception:
        cpu, mem = 50.0, 50.0
    limit = 4
    if max(cpu, mem) >= 85:
        limit = 1
    elif max(cpu, mem) >= 70:
        limit = 2
    return max(1, min(int(requested or 4), limit))


def execute_parallel(tasks: list[dict[str, Any]] | None = None, max_workers: int | None = None, player: Any = None) -> dict[str, Any]:
    """Executa apenas ações internas seguras em paralelo.

    Cada tarefa: {"id": "...", "action": "index_project", "params": {...}}.
    O resultado é persistido e auditado. Falhas isoladas não derrubam as demais.
    """
    tasks = tasks or []
    if not tasks:
        return {"ok": False, "message": "Nenhuma tarefa fornecida."}
    if any(str(t.get("action", "")).strip().lower() not in _PARALLEL_ACTIONS for t in tasks):
        return {"ok": False, "message": "Há ação não permitida para execução paralela."}
    if len(tasks) > 12:
        return {"ok": False, "message": "Limite de 12 tarefas paralelas por lote."}
    workers = _adaptive_workers(max_workers)
    started = time.monotonic()
    results: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="rafael-task") as pool:
        futures = {}
        for idx, task in enumerate(tasks):
            task_id = str(task.get("id") or f"task-{idx+1}")
            action = str(task.get("action", "")).strip().lower()
            params = dict(task.get("params") or {})
            futures[pool.submit(_dispatch_internal, action, params, player)] = task_id
        for future in as_completed(futures):
            task_id = futures[future]
            try:
                results[task_id] = future.result()
            except Exception as exc:
                results[task_id] = {"ok": False, "error": type(exc).__name__, "message": str(exc)}
    result = {"ok": all(bool(v.get("ok")) for v in results.values()), "workers": workers, "task_count": len(tasks), "elapsed": round(time.monotonic() - started, 3), "results": results}
    _audit("parallel_batch", {"workers": workers, "task_count": len(tasks), "ok": result["ok"], "elapsed": result["elapsed"]})
    return result


def _validate_result(value: Any) -> tuple[bool, str]:
    if not isinstance(value, dict):
        return False, "resultado não estruturado"
    if value.get("ok") is False:
        return False, str(value.get("message") or value.get("error") or "operação falhou")
    return True, "ok"


def execute_graph(nodes: list[dict[str, Any]] | None = None, max_workers: int | None = None, player: Any = None) -> dict[str, Any]:
    """Executa um DAG simples de ações internas, em ondas paralelas."""
    nodes = nodes or []
    if not nodes:
        return {"ok": False, "message": "Nenhum nó fornecido."}
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    if len(by_id) != len(nodes):
        return {"ok": False, "message": "IDs de nós devem ser únicos e não vazios."}
    for node in nodes:
        action = str(node.get("action", "")).strip().lower()
        if action not in _PARALLEL_ACTIONS:
            return {"ok": False, "message": f"Ação não permitida no grafo: {action}"}
        for dep in node.get("depends_on", []) or []:
            if str(dep) not in by_id:
                return {"ok": False, "message": f"Dependência inexistente: {dep}"}
    completed: dict[str, Any] = {}
    pending = set(by_id)
    waves = 0
    max_nodes = len(nodes)
    while pending:
        ready = [nid for nid in pending if all(dep in completed for dep in (by_id[nid].get("depends_on") or []))]
        if not ready:
            return {"ok": False, "message": "Ciclo ou dependência impossível detectada.", "completed": completed}
        waves += 1
        batch = []
        for nid in ready:
            n = by_id[nid]
            params = dict(n.get("params") or {})
            context_inputs = {dep: completed[dep] for dep in (n.get("depends_on") or [])}
            if context_inputs:
                params.setdefault("dependency_results", context_inputs)
            batch.append({"id": nid, "action": n["action"], "params": params})
        batch_result = execute_parallel(batch, max_workers=max_workers, player=player)
        for nid, value in batch_result["results"].items():
            ok, reason = _validate_result(value)
            completed[nid] = {"ok": ok, "reason": reason, "result": value}
            if not ok:
                _audit("graph_node_failed", {"node": nid, "reason": reason})
        pending.difference_update(ready)
        if waves > max_nodes:
            return {"ok": False, "message": "Limite de segurança do grafo excedido."}
    overall_ok = all(v["ok"] for v in completed.values())
    result = {"ok": overall_ok, "waves": waves, "node_count": len(nodes), "results": completed}
    _audit("graph_completed", {"ok": overall_ok, "waves": waves, "node_count": len(nodes)})
    return result


def route(action: str, params: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    if action == "super_agent":
        from actions.super_agent import super_agent
        delegated = dict(params or {})
        delegated["action"] = str(delegated.get("super_action", "status")).strip().lower()
        return super_agent(delegated, player=player)
    p = params or {}
    if action == "capabilities":
        return list_capabilities()
    if action == "plan":
        return plan(str(p.get("goal", "")))
    if action == "context":
        return fuse_context(player)
    if action == "index_project":
        return index_project(str(p.get("project_dir", "")))
    if action == "diagnose_bug":
        return diagnose_bug(str(p.get("error", "")), str(p.get("project_dir", "")))
    if action == "refactor_plan":
        return plan_refactor(p.get("files") or [], str(p.get("goal", "")))
    if action == "test":
        return run_safe_test(str(p.get("command", "compileall")), str(p.get("cwd", "")))
    if action == "git":
        return git_action(str(p.get("git_action", "status")), str(p.get("cwd", "")), str(p.get("message", "")), bool(p.get("confirmed", False)))
    if action == "rollback":
        return restore_last_backup(str(p.get("path", "")), bool(p.get("confirmed", False)))
    if action == "reinforcement_feedback":
        return reinforcement_feedback(str(p.get("strategy", "")), p.get("reward", 0), str(p.get("context", "")))
    if action == "reinforcement_select":
        return reinforcement_select(p.get("actions") or [], str(p.get("context", "")))
    if action == "reinforcement_status":
        return reinforcement_status()
    if action == "reinforcement_reset":
        return reinforcement_reset(bool(p.get("confirmed", False)))
    if action == "resource_policy":
        return resource_policy(p.get("cpu"), p.get("memory"))
    if action == "parallel":
        return execute_parallel(p.get("tasks") or [], p.get("max_workers"), player)
    if action == "graph":
        return execute_graph(p.get("nodes") or [], p.get("max_workers"), player)
    return {"ok": False, "message": f"Ação do orquestrador desconhecida: {action}"}


def agent_orchestrator(parameters: dict[str, Any] | None = None, player: Any = None, **_: Any) -> dict[str, Any]:
    p = parameters or {}
    return route(str(p.get("action", "capabilities")).strip().lower(), p, player)
