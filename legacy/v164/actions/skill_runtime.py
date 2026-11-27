"""Event handlers for lightweight declarative skills.

Only fixed, audited handlers live here.  A skill can select a handler but cannot
supply executable code or an arbitrary command.  Handlers are invoked only when
an event is emitted by an existing Rafael subsystem.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import py_compile
from pathlib import Path
from typing import Any


def _run(argv: list[str], cwd: str | None = None, timeout: int = 20) -> dict:
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return {"returncode": p.returncode, "stdout": p.stdout[-2500:], "stderr": p.stderr[-2500:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc)}


def _quality(payload: dict, config: dict) -> dict:
    path = Path(str(payload.get("path", "")))
    if not path.is_file():
        return {"ok": False, "reason": "arquivo não encontrado"}
    results = []
    if path.suffix.lower() == ".py":
        try:
            py_compile.compile(str(path), doraise=True)
            results.append("py_compile: OK")
        except py_compile.PyCompileError as exc:
            results.append(f"py_compile: FALHOU: {exc.msg}")
    # Optional tools: no installation is attempted.
    if shutil.which("ruff"):
        if bool(config.get("format", False)) and path.suffix.lower() == ".py":
            rfmt = _run(["ruff", "format", str(path)], timeout=12)
            results.append(f"ruff format: {'OK' if rfmt['returncode'] == 0 else rfmt['stderr'] or rfmt['stdout']}")
        r = _run(["ruff", "check", str(path)], timeout=12)
        results.append(f"ruff: {'OK' if r['returncode'] == 0 else r['stderr'] or r['stdout']}")
    elif shutil.which("black") and bool(config.get("format", False)) and path.suffix.lower() == ".py":
        rfmt = _run(["black", str(path)], timeout=15)
        results.append(f"black: {'OK' if rfmt['returncode'] == 0 else rfmt['stderr'] or rfmt['stdout']}")
    else:
        results.append("formatador: não instalado (ignorado)")
    if shutil.which("bandit") and path.suffix.lower() == ".py":
        r = _run(["bandit", "-q", str(path)], timeout=15)
        results.append(f"bandit: {'OK' if r['returncode'] == 0 else 'alerta encontrado'}")
    return {"ok": True, "file": str(path), "results": results}


def _dependency_shield(payload: dict, config: dict) -> dict:
    project = Path(str(payload.get("project_dir") or ".")).resolve()
    kind = str(payload.get("manager", "")).lower()
    if kind in {"pip", "python", ""} and (project / "requirements.txt").exists():
        if shutil.which("pip-audit"):
            return {"ok": True, "audit": _run(["pip-audit", "-r", str(project / "requirements.txt")], cwd=str(project), timeout=45)}
        return {"ok": True, "status": "pip-audit não instalado; nenhuma instalação foi feita pelo sentinel."}
    if kind in {"npm", "node", ""} and (project / "package-lock.json").exists():
        if shutil.which("npm"):
            return {"ok": True, "audit": _run(["npm", "audit", "--audit-level=high"], cwd=str(project), timeout=45)}
        return {"ok": True, "status": "npm não encontrado."}
    return {"ok": True, "status": "nenhum manifesto compatível encontrado."}


def _failure_followup(payload: dict, config: dict) -> dict:
    error = " ".join(str(payload.get("error", "")).split())[:int(config.get("max_error", 4000) or 4000)]
    command = str(payload.get("command", ""))[:300]
    prompt = (
        "Analise a falha abaixo. Identifique a causa raiz, indique o arquivo/linha "
        "mais provável e proponha a menor correção possível. Não altere áudio/microfone.\n"
        f"Comando: {command}\nErro: {error}"
    )
    return {"ok": True, "prompt": prompt}


def _resource(payload: dict, config: dict) -> dict:
    cpu = float(payload.get("cpu", 0) or 0)
    memory = float(payload.get("memory", 0) or 0)
    disk = float(payload.get("disk", 0) or 0)
    cpu_limit = float(config.get("cpu", 85) or 85)
    mem_limit = float(config.get("memory", 85) or 85)
    disk_limit = float(config.get("disk", 90) or 90)
    exceeded = cpu >= cpu_limit or memory >= mem_limit or disk >= disk_limit
    return {"ok": True, "alert": exceeded,
            "cpu": round(cpu, 1), "memory": round(memory, 1), "disk": round(disk, 1),
            "limits": {"cpu": cpu_limit, "memory": mem_limit, "disk": disk_limit}}


def _resource_log(payload: dict, config: dict) -> dict:
    base = Path(__file__).resolve().parent.parent / "memory"
    path = base / "resource_drain.log"
    try:
        base.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"at": time.time(), "cpu": payload.get("cpu"), "memory": payload.get("memory")}, ensure_ascii=False)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        # Keep this log bounded without a database or worker.
        if path.stat().st_size > 256_000:
            text = path.read_text(encoding="utf-8").splitlines()[-500:]
            path.write_text("\n".join(text) + "\n", encoding="utf-8")
        return {"ok": True, "path": str(path)}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def _incident(payload: dict, config: dict) -> dict:
    # Only reversible, non-destructive remediation is offered automatically.
    # The existing runtime may consume this recommendation and decide whether
    # to pause optional work; no process killing happens here.
    return {"ok": True, "action": "pause_optional_work", "reason": "resource/security anomaly", "automatic_kill": False}


def _security(payload: dict, config: dict) -> dict:
    text = str(payload.get("message", payload.get("error", ""))).lower()
    event_id = int(payload.get("event_id", 0) or 0)
    suspicious_ids = {4625, 4648, 1102, 7045}
    critical_ids = {41, 6008, 7031, 7034}
    suspicious = event_id in suspicious_ids or any(x in text for x in (
        "failed logon", "falha de login", "persistence", "service installation", "instalação de serviço"))
    critical = event_id in critical_ids
    return {"ok": True, "suspicious": suspicious, "critical": critical,
            "event_id": event_id, "summary": str(payload.get("message", ""))[:500]}


def _screenshot(payload: dict, config: dict) -> dict:
    source = Path(str(payload.get("image_path", "")))
    if not source.is_file() or not config.get("on_critical", True):
        return {"ok": False, "reason": "imagem crítica não fornecida"}
    vault = Path(__file__).resolve().parent.parent / "memory" / "screenshot_vault"
    vault.mkdir(parents=True, exist_ok=True)
    target = vault / f"{int(time.time())}_{source.name}"
    try:
        shutil.copy2(source, target)
        return {"ok": True, "path": str(target)}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def _speech(payload: dict, config: dict) -> dict:
    command = " ".join(str(payload.get("text", "")).lower().split())
    mappings = {"abrir google": "open_google", "mostrar status": "system_status", "parar monitoramento": "stop_monitor"}
    return {"ok": True, "action": mappings.get(command), "audio_pipeline_changed": False}


def _manual(payload: dict, handler: str, config: dict) -> dict:
    # These skills are intentionally planning/data helpers until their native
    # service is explicitly invoked by the existing tool dispatcher.
    return {"ok": True, "handler": handler, "status": "ready", "payload_keys": sorted(payload)[:20]}



def _pixel_clicker(payload: dict, config: dict) -> dict:
    image = str(payload.get("image") or config.get("image") or "").strip()
    if not image:
        return {"ok": False, "status": "informe image"}
    try:
        import pyautogui
    except ImportError:
        return {"ok": False, "status": "pyautogui não instalado; nenhuma instalação automática foi feita"}
    try:
        box = pyautogui.locateOnScreen(image, confidence=float(config.get("confidence", 0.88)), region=config.get("region"))
        if not box:
            return {"ok": True, "found": False}
        if not bool(payload.get("confirmed", config.get("confirmed", False))):
            return {"ok": True, "found": True, "requires_confirmation": True, "box": tuple(box)}
        x, y = pyautogui.center(box); pyautogui.click(x, y)
        return {"ok": True, "found": True, "clicked": [x, y]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _form_pipeline(payload: dict, config: dict) -> dict:
    # Planning-only by default. Actual typing requires explicit confirmation and
    # a template image/field map; secrets are never accepted in skill config.
    return {"ok": True, "status": "form pipeline ready", "requires_confirmation": True,
            "fields": list((payload.get("fields") or {}).keys())[:30]}


def _file_sorter(payload: dict, config: dict) -> dict:
    from pathlib import Path
    root = Path(str(payload.get("folder") or config.get("folder") or "")).expanduser()
    if not root.is_dir(): return {"ok": False, "error": "pasta não encontrada"}
    moved = []
    mapping = config.get("mapping", {"pdf":"PDF", "png":"Imagens", "jpg":"Imagens", "jpeg":"Imagens", "py":"Codigo", "js":"Codigo"})
    for item in list(root.iterdir())[:1000]:
        if not item.is_file(): continue
        folder = mapping.get(item.suffix.lower().lstrip("."), config.get("other", "Outros"))
        target_dir = root / str(folder)
        if target_dir == item.parent: continue
        target_dir.mkdir(exist_ok=True)
        target = target_dir / item.name
        if target.exists(): continue
        if not bool(payload.get("confirmed", False)): continue
        item.rename(target); moved.append(str(target))
    return {"ok": True, "moved": moved, "requires_confirmation": not bool(payload.get("confirmed", False))}


def _proactive_loader(payload: dict, config: dict) -> dict:
    from actions.plugin_loader import control
    return control(
        action=str(payload.get("loader_action", payload.get("action", "status"))),
        confirmed=bool(payload.get("confirmed", False)),
        interval_seconds=float(payload.get("interval_seconds", config.get("interval_seconds", 30))),
        thresholds=payload.get("thresholds") or config.get("thresholds"),
    )

def _av_recorder(payload: dict, config: dict) -> dict:
    from actions.intelligent_recorder import control
    action = str(payload.get("action", "status"))
    return control(
        action=action,
        name=str(payload.get("name", "")),
        duration_seconds=float(payload.get("duration_seconds", 0) or 0),
        fps=int(payload.get("fps", 10) or 10),
        width=int(payload.get("width", 1280) or 1280),
        height=int(payload.get("height", 720) or 720),
        path=str(payload.get("path", "")),
        confirmed=bool(payload.get("confirmed", config.get("confirmed", False))),
    )

def _cloud_trigger(payload: dict, config: dict) -> dict:
    return {"ok": True, "status": "ready", "requires_confirmation": True,
            "provider": str(payload.get("provider", config.get("provider", "configured"))),
            "note": "Integrações externas devem usar endpoints configurados e não recebem dados privados por padrão."}

def _advanced(payload: dict, config: dict) -> dict:
    from actions.advanced_capabilities import advanced_operation
    action = str(payload.get("advanced_action") or config.get("advanced_action") or "offline").strip().lower()
    args = dict(config or {})
    args.update({k: v for k, v in payload.items() if k not in {"event", "source"}})
    return advanced_operation(action, **args)


def _login_sentinel(payload: dict, config: dict) -> dict:
    from actions.advanced_capabilities import unauthorized_login_sentinel
    return unauthorized_login_sentinel(
        event_id=int(payload.get("event_id", 4625) or 4625),
        failures=int(payload.get("failures", 1) or 1),
        confirmed=bool(payload.get("confirmed", config.get("confirmed", False))),
    )

def _usb_event(payload: dict, config: dict) -> dict:
    from actions.usb_event_security import usb_event_security
    params = dict(payload)
    params.update({k: v for k, v in config.items() if k not in params})
    return usb_event_security(params)

def _process_failure(payload: dict, config: dict) -> dict:
    from actions.advanced_capabilities import process_failure_agent
    return process_failure_agent(str(payload.get("process_name", payload.get("process", ""))),
                                 str(payload.get("error", payload.get("message", ""))))

_HANDLERS = {
    "code_quality_sentinel": _quality,
    "dependency_shield": _dependency_shield,
    "failure_followup_agent": _failure_followup,
    "anomaly_detection_monitor": _resource,
    "resource_drain_optimizer": _resource,
    "automated_incident_resolver": _incident,
    "dynamic_threshold_alert": _resource,
    "resource_drain_logger": _resource_log,
    "system_health_audit": _security,
    "security_log_watcher": _security,
    "malware_persistence_check": _security,
    "automated_screenshot_vault": _screenshot,
    "ocr_context_extractor": lambda p, c: {"ok": True, "status": "OCR local opcional; imagem fornecida", "image_path": p.get("image_path", "")},
    "speech_to_action_trigger": _speech,
    "auto_priority_shifter": _incident,
    "pixel_intelligent_clicker": _pixel_clicker,
    "automated_form_pipeline": _form_pipeline,
    "file_type_sorter_pro": _file_sorter,
    "simultaneous_av_recorder": _av_recorder,
    "intelligent_recorder": _av_recorder,
    "cloud_integration_trigger": _cloud_trigger,
    "proactive_system_sentinel": _proactive_loader,
    "arduino_serial_gateway": lambda p, c: _advanced({**p, "advanced_action": "serial"}, c),
    "iot_physical_trigger": lambda p, c: _advanced({**p, "advanced_action": "iot_trigger"}, c),
    "peripheral_health_ping": lambda p, c: _advanced({**p, "advanced_action": "peripheral_health"}, c),
    "web_bridge_navigator": lambda p, c: _advanced({**p, "advanced_action": "web_navigator"}, c),
    "background_cron_engine": lambda p, c: _advanced({**p, "advanced_action": "schedule"}, c),
    "swarm_specialist_orchestrator": lambda p, c: _advanced({**p, "advanced_action": "swarm"}, c),
    "semantic_memory_vault": lambda p, c: _advanced({**p, "advanced_action": "memory"}, c),
    "offline_agent_core": lambda p, c: _advanced({**p, "advanced_action": "offline"}, c),
    "autonomous_script_executor": lambda p, c: _advanced({**p, "advanced_action": "schedule"}, c),
    "dependency_shield_scanner": lambda p, c: _advanced({**p, "advanced_action": "dependency_shield"}, c),
    "thermal_governor_active": lambda p, c: _advanced({**p, "advanced_action": "thermal"}, c),
    "waitable_timer_wakeup": lambda p, c: _advanced({**p, "advanced_action": "waitable_timer"}, c),
    "unauthorized_login_sentinel": _login_sentinel,
    "process_failure_agent": _process_failure,
    "bluetooth_proximity_lock": lambda p, c: _advanced({**p, "advanced_action": "bluetooth_proximity"}, c),
    "wifi_adapter_sensing": lambda p, c: _advanced({**p, "advanced_action": "wifi_health"}, c),
    "gui_context_extractor": lambda p, c: _advanced({**p, "advanced_action": "gui_ocr"}, c),
    "local_email_digest": lambda p, c: _advanced({**p, "advanced_action": "email_digest"}, c),
    "usb_event_security": _usb_event,
    "ifb_site_change_monitor": lambda p, c: __import__("actions.site_change_monitor", fromlist=["configure"]).configure(str(p.get("action", "status")), float(p.get("interval_minutes", c.get("interval_minutes", 60)) or 60), bool(p.get("confirmed", False))),
    "background_mode": lambda p, c: __import__("actions.background_mode", fromlist=["background_mode"]).background_mode(str(p.get("action", "status")), c.get("player")),
    "resource_hardware_guardian": lambda p, c: __import__("core.runtime_optimizer", fromlist=["hardware_guardian"]).hardware_guardian(c.get("player"), float(c.get("threshold_c", p.get("threshold_c", 85)) or 85)),
    "nead_student_monitor": lambda p, c: __import__("actions.nead_student_monitor", fromlist=["nead_student_monitor"]).nead_student_monitor({**c, **p}),
}



def dispatch(event: str, payload: dict, skills: list[dict]) -> dict:
    matched = []
    for skill in skills:
        for step in skill.get("steps", []):
            if step.get("action") == "event" and step.get("event") == event:
                handler = step.get("handler")
                fn = _HANDLERS.get(handler)
                if fn:
                    matched.append({"skill": skill.get("name"), "handler": handler,
                                    "result": fn(payload, step.get("config", {}))})
                elif handler in {"email_scheduler_pro", "transaction_categorizer", "birthday_reminder_system"}:
                    matched.append({"skill": skill.get("name"), "handler": handler,
                                    "result": _manual(payload, handler, step.get("config", {}))})
    return {"ok": True, "event": event, "matched": matched}
