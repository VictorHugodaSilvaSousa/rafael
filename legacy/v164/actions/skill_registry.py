"""Lightweight declarative skills for Rafael.

Skills are JSON workflows.  Generated skills never contain Python/shell code.
Event skills are routed through a small allow-list of built-in handlers, so the
assistant can learn useful automations without loading a heavy plugin runtime.
Audio/microphone code is intentionally outside this module.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = BASE_DIR / "memory" / "skills"
MAX_SKILLS = 80
MAX_STEPS = 8
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")
_ALLOWED_ACTIONS = {"open_url", "search", "notify", "timer", "event"}
_ALLOWED_EVENTS = {
    "afterFileEdit", "beforeDependencyInstall", "afterDependencyInstall",
    "testFailure", "resourceAnomaly", "securityEvent", "systemHealth", "usbInserted", "manual",
}
_ALLOWED_HANDLERS = {
    "code_quality_sentinel", "dependency_shield", "failure_followup_agent",
    "anomaly_detection_monitor", "resource_drain_optimizer",
    "automated_incident_resolver", "dynamic_threshold_alert",
    "resource_drain_logger", "system_health_audit", "security_log_watcher",
    "malware_persistence_check", "automated_screenshot_vault",
    "ocr_context_extractor", "speech_to_action_trigger", "auto_priority_shifter",
    "transaction_categorizer", "birthday_reminder_system", "email_scheduler_pro",
    "pixel_intelligent_clicker", "automated_form_pipeline", "file_type_sorter_pro",
    "simultaneous_av_recorder", "cloud_integration_trigger", "dynamic_threshold_alert",
    "arduino_serial_gateway", "iot_physical_trigger", "peripheral_health_ping", "web_bridge_navigator",
    "background_cron_engine", "swarm_specialist_orchestrator", "semantic_memory_vault", "offline_agent_core",
    "autonomous_script_executor", "dependency_shield_scanner", "thermal_governor_active", "waitable_timer_wakeup",
    "unauthorized_login_sentinel", "process_failure_agent", "bluetooth_proximity_lock", "wifi_adapter_sensing",
    "gui_context_extractor", "local_email_digest", "usb_event_security", "advanced_operations", "conversation_delegate", "background_mode", "resource_hardware_guardian", "nead_student_monitor",
}


def _path(name: str) -> Path:
    return SKILLS_DIR / f"{name}.json"


def _normal_name(value: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "_", str(value or "").strip().lower()).strip("_")[:48]


def _canonical_url(value: str) -> str:
    raw = str(value or "").strip()
    aliases = {
        "google": "https://www.google.com", "google.com": "https://www.google.com",
        "youtube": "https://www.youtube.com", "youtube.com": "https://www.youtube.com",
    }
    return aliases.get(raw.lower(), raw)


def _valid_url(value: str) -> bool:
    parsed = urlparse(str(value or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and not parsed.username and not parsed.password


def _validate_step(step: object) -> dict | None:
    if not isinstance(step, dict):
        return None
    action = str(step.get("action", "")).strip().lower()
    if action not in _ALLOWED_ACTIONS:
        return None
    if action == "open_url":
        url = _canonical_url(step.get("url", ""))
        return {"action": action, "url": url[:500]} if _valid_url(url) else None
    if action == "search":
        target = str(step.get("target", "google")).strip().lower()
        query = " ".join(str(step.get("query", "")).split())[:300]
        if target not in {"google", "youtube"}:
            return None
        if not query:
            return {"action": "open_url", "url": "https://www.youtube.com" if target == "youtube" else "https://www.google.com"}
        return {"action": action, "target": target, "query": query}
    if action == "notify":
        text = " ".join(str(step.get("text", "")).split())[:300]
        return {"action": action, "text": text} if text else None
    if action == "timer":
        try:
            seconds = int(step.get("seconds", 0) or 0)
        except (TypeError, ValueError):
            return None
        label = " ".join(str(step.get("label", "Lembrete")).split())[:80] or "Lembrete"
        return {"action": action, "seconds": seconds, "label": label} if 1 <= seconds <= 86400 else None
    event = str(step.get("event", "")).strip()
    handler = str(step.get("handler", "")).strip()
    if event not in _ALLOWED_EVENTS or handler not in _ALLOWED_HANDLERS:
        return None
    config = step.get("config", {})
    if not isinstance(config, dict):
        config = {}
    return {"action": "event", "event": event, "handler": handler, "config": _safe_config(config)}


def _safe_config(value: dict) -> dict:
    # Keep skill JSON small and prevent accidental secret storage.
    result = {}
    for key, item in list(value.items())[:12]:
        k = str(key)[:40]
        if any(word in k.lower() for word in ("token", "password", "secret", "api_key", "apikey")):
            continue
        if isinstance(item, (str, int, float, bool)) or item is None:
            result[k] = item
        elif isinstance(item, list):
            result[k] = [str(x)[:120] for x in item[:12]]
    return result


def _load(name: str) -> dict | None:
    try:
        data = json.loads(_path(name).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("enabled", True):
            return None
        steps = [_validate_step(item) for item in data.get("steps", [])[:MAX_STEPS]]
        steps = [item for item in steps if item is not None]
        if not steps:
            return None
        data["steps"] = steps
        return data
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None


def list_skills() -> dict:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for path in sorted(SKILLS_DIR.glob("*.json")):
        data = _load(path.stem)
        if data:
            items.append({
                "name": path.stem, "description": data.get("description", ""),
                "triggers": data.get("triggers", []), "steps": len(data["steps"]),
                "enabled": bool(data.get("enabled", True)),
            })
    return {"ok": True, "skills": items}


def create_skill(name: str, description: str, triggers: list | None, steps: list | None, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "A criação de uma skill precisa de confirmação explícita."}
    name = _normal_name(name)
    if not _NAME_RE.fullmatch(name):
        return {"ok": False, "error": "Nome inválido. Use letras minúsculas, números, hífen ou sublinhado."}
    existing = _path(name).exists()
    if len(list(SKILLS_DIR.glob("*.json"))) >= MAX_SKILLS and not existing:
        return {"ok": False, "error": "Limite local de skills atingido."}
    normalized = [_validate_step(item) for item in (steps or [])[:MAX_STEPS]]
    normalized = [item for item in normalized if item is not None]
    if not normalized:
        return {"ok": False, "error": "A skill precisa ter ao menos uma etapa válida."}
    trigger_list = [" ".join(str(item).split())[:80] for item in (triggers or [])[:8] if str(item).strip()]
    payload = {
        "name": name, "description": " ".join(str(description or "").split())[:240],
        "triggers": trigger_list, "steps": normalized, "enabled": True,
        "created_at": int(time.time()), "schema": 2,
    }
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    _path(name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "skill": {"name": name, "steps": normalized, "triggers": trigger_list}}


def create_template(template: str, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "Criar uma skill pronta exige confirmação explícita."}
    key = _normal_name(template)
    blueprint = SKILL_TEMPLATES.get(key)
    if not blueprint:
        return {"ok": False, "error": f"Template desconhecido. Disponíveis: {', '.join(sorted(SKILL_TEMPLATES))}"}
    return create_skill(key, blueprint["description"], blueprint["triggers"], blueprint["steps"], True)


def set_enabled(name: str, enabled: bool, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "Alterar uma skill precisa de confirmação explícita."}
    name = _normal_name(name)
    path = _path(name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["enabled"] = bool(enabled)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"ok": True, "name": name, "enabled": bool(enabled)}
    except (OSError, json.JSONDecodeError):
        return {"ok": False, "error": "Skill não encontrada ou inválida."}


def delete_skill(name: str, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "Excluir uma skill precisa de confirmação explícita."}
    try:
        _path(_normal_name(name)).unlink()
        return {"ok": True, "deleted": _normal_name(name)}
    except OSError:
        return {"ok": False, "error": "Skill não encontrada."}


def run_skill(name: str) -> dict:
    data = _load(_normal_name(name))
    if not data:
        return {"ok": False, "error": "Skill não encontrada, desativada ou inválida."}
    return {"ok": True, "name": data["name"], "steps": data["steps"]}


def dispatch_event(event: str, payload: dict | None = None) -> dict:
    """Run only registered built-in handlers for an event. No generated code is executed."""
    from actions.skill_runtime import dispatch
    event = str(event or "").strip()
    if event not in _ALLOWED_EVENTS:
        return {"ok": False, "error": "Evento não permitido."}
    return dispatch(event, payload or {}, list_enabled_skills())


def list_enabled_skills() -> list[dict]:
    result = []
    for path in SKILLS_DIR.glob("*.json"):
        data = _load(path.stem)
        if data and data.get("enabled", True):
            result.append(data)
    return result


def skill_action(action: str, args: dict) -> dict:
    action = str(action or "list").strip().lower()
    args = args or {}
    if action == "list":
        return list_skills()
    if action in {"create", "learn"}:
        return create_skill(args.get("name", ""), args.get("description", ""), args.get("triggers"), args.get("steps"), bool(args.get("confirmed", False)))
    if action in {"template", "create_template"}:
        return create_template(args.get("template", args.get("name", "")), bool(args.get("confirmed", False)))
    if action == "run":
        return run_skill(args.get("name", ""))
    if action == "emit":
        return dispatch_event(args.get("event", ""), args)
    if action == "enable":
        return set_enabled(args.get("name", ""), True, bool(args.get("confirmed", False)))
    if action == "disable":
        return set_enabled(args.get("name", ""), False, bool(args.get("confirmed", False)))
    if action == "delete":
        return delete_skill(args.get("name", ""), bool(args.get("confirmed", False)))
    return {"ok": False, "error": "Ação inválida."}


# Ready-to-create skills. They are definitions, not background workers.
SKILL_TEMPLATES = {
    "code_quality_sentinel": {
        "description": "Após editar um arquivo, executa verificações locais leves de sintaxe e qualidade.",
        "triggers": ["depois de salvar um arquivo", "afterFileEdit", "verifique a qualidade do código"],
        "steps": [{"action": "event", "event": "afterFileEdit", "handler": "code_quality_sentinel", "config": {"format": True}}],
    },
    "dependency_shield": {
        "description": "Após comandos de instalação, audita dependências Python/Node quando ferramentas de auditoria estão disponíveis.",
        "triggers": ["depois de pip install", "depois de npm install", "audite minhas dependências"],
        "steps": [{"action": "event", "event": "afterDependencyInstall", "handler": "dependency_shield", "config": {"audit": True}}],
    },
    "failure_followup_agent": {
        "description": "Quando uma execução de teste falha, produz um diagnóstico curto e um prompt de correção.",
        "triggers": ["quando os testes falharem", "Stop", "corrija o erro do teste"],
        "steps": [{"action": "event", "event": "testFailure", "handler": "failure_followup_agent", "config": {"max_error": 4000}}],
    },
    "anomaly_detection_monitor": {
        "description": "Analisa eventos de recursos e segurança e só alerta quando há desvio relevante.",
        "triggers": ["monitore anomalias", "detecte desvios reais"],
        "steps": [{"action": "event", "event": "resourceAnomaly", "handler": "anomaly_detection_monitor", "config": {"z_score": 3.0}}],
    },
    "resource_drain_optimizer": {
        "description": "Detecta consumo sustentado de CPU/RAM e sugere ou aplica apenas otimizações seguras do próprio Rafael.",
        "triggers": ["monitore gargalos", "evite lentidão", "otimize recursos"],
        "steps": [{"action": "event", "event": "resourceAnomaly", "handler": "resource_drain_optimizer", "config": {"cpu": 85, "memory": 85}}],
    },
    "automated_incident_resolver": {
        "description": "Diante de anomalia, executa somente remediações locais allowlisted e reversíveis.",
        "triggers": ["resolva incidentes automaticamente", "corrija anomalias"],
        "steps": [{"action": "event", "event": "resourceAnomaly", "handler": "automated_incident_resolver", "config": {}}],
    },
    "dynamic_threshold_alert": {
        "description": "Avisa quando CPU ou memória ultrapassam limites configurados por alguns ciclos.",
        "triggers": ["avise se cpu passar de 80", "monitore cpu e memória"],
        "steps": [{"action": "event", "event": "resourceAnomaly", "handler": "dynamic_threshold_alert", "config": {"cpu": 80, "memory": 85}}],
    },
    "resource_drain_logger": {
        "description": "Registra amostras de CPU e memória em log local pequeno para diagnóstico.",
        "triggers": ["registre consumo de recursos", "descubra o que causa picos"],
        "steps": [{"action": "event", "event": "resourceAnomaly", "handler": "resource_drain_logger", "config": {"max_rows": 500}}],
    },
    "system_health_audit": {
        "description": "Resume eventos críticos do sistema disponíveis localmente, sem iniciar varreduras pesadas.",
        "triggers": ["faça auditoria da saúde do sistema", "resuma falhas recentes"],
        "steps": [{"action": "event", "event": "securityEvent", "handler": "system_health_audit", "config": {}}],
    },
    "security_log_watcher": {
        "description": "Classifica eventos defensivos locais e alerta para padrões de login suspeitos.",
        "triggers": ["monitore falhas de login", "vigie eventos de segurança"],
        "steps": [{"action": "event", "event": "securityEvent", "handler": "security_log_watcher", "config": {}}],
    },
    "malware_persistence_check": {
        "description": "Procura sinais defensivos de persistência em dados fornecidos pelo monitor, sem remover arquivos.",
        "triggers": ["verifique persistência", "procure sinais de malware"],
        "steps": [{"action": "event", "event": "securityEvent", "handler": "malware_persistence_check", "config": {}}],
    },
    "automated_screenshot_vault": {
        "description": "Guarda uma captura somente quando um evento crítico fornecer explicitamente uma imagem.",
        "triggers": ["salve uma captura quando houver erro crítico"],
        "steps": [{"action": "event", "event": "securityEvent", "handler": "automated_screenshot_vault", "config": {"on_critical": True}}],
    },
    "ocr_context_extractor": {
        "description": "Extrai texto de uma imagem fornecida pelo evento usando OCR local disponível, sem modelo externo.",
        "triggers": ["leia o erro da tela", "extraia texto da imagem"],
        "steps": [{"action": "event", "event": "securityEvent", "handler": "ocr_context_extractor", "config": {}}],
    },
    "speech_to_action_trigger": {
        "description": "Mapeia texto de fala já reconhecido para comandos allowlisted; não altera o pipeline de áudio.",
        "triggers": ["dispare ações por voz offline"],
        "steps": [{"action": "event", "event": "manual", "handler": "speech_to_action_trigger", "config": {}}],
    },
    "auto_priority_shifter": {
        "description": "Quando o sistema estiver sob carga, sinaliza tarefas opcionais do Rafael para serem pausadas.",
        "triggers": ["priorize o assistente quando estiver pesado"],
        "steps": [{"action": "event", "event": "resourceAnomaly", "handler": "auto_priority_shifter", "config": {}}],
    },
    "email_scheduler_pro": {
        "description": "Agenda um envio apenas quando o usuário fornecer destinatário, conteúdo e horário; não envia sozinho.",
        "triggers": ["agende o envio deste relatório"],
        "steps": [{"action": "event", "event": "manual", "handler": "email_scheduler_pro", "config": {}}],
    },
    "nead_student_monitor": {
        "description": "Monitora o NEAD IFB/Moodle por perfil, cursos, alunos, atividades, progresso e acessos permitidos, com histórico local e análise diária.",
        "triggers": ["analise o NEAD", "monitore meus alunos no NEAD", "quem não acessou o NEAD", "acompanhe minhas turmas"],
        "steps": [{"action":"event","event":"manual","handler":"nead_student_monitor","config":{"analysis_time":"07:00","alert_days":7,"history_enabled":True}}]
    },
    "conversation_delegate": {
        "description": "Gerencia uma conversa delegada com limites locais, histórico curto e divulgação explícita de que as respostas são de uma IA.",
        "triggers": ["inicie uma conversa delegada", "prepare respostas para essa conversa", "acompanhe essa conversa"],
        "steps": [{"action":"event","event":"manual","handler":"conversation_delegate","config":{}}]
    },
    "transaction_categorizer": {
        "description": "Classifica transações de um arquivo local fornecido pelo usuário, sem movimentar dinheiro.",
        "triggers": ["categorize meus gastos"],
        "steps": [{"action": "event", "event": "manual", "handler": "transaction_categorizer", "config": {}}],
    },
    "birthday_reminder_system": {
        "description": "Consulta datas de aniversário de uma base local fornecida e prepara lembretes.",
        "triggers": ["quem faz aniversário esta semana"],
        "steps": [{"action": "event", "event": "manual", "handler": "birthday_reminder_system", "config": {}}],
    },
    "pixel_intelligent_clicker": {"description": "Localiza botões por imagem e clica somente após confirmação.", "triggers": ["clique no botão pela imagem"], "steps": [{"action":"event","event":"manual","handler":"pixel_intelligent_clicker","config":{"confidence":0.88}}]},
    "automated_form_pipeline": {"description": "Prepara preenchimento de formulários a partir de dados locais, com confirmação.", "triggers": ["preencha o formulário com a planilha"], "steps": [{"action":"event","event":"manual","handler":"automated_form_pipeline","config":{}}]},
    "file_type_sorter_pro": {"description": "Organiza arquivos locais por extensão sem apagar nada.", "triggers": ["organize meus arquivos por tipo"], "steps": [{"action":"event","event":"manual","handler":"file_type_sorter_pro","config":{}}]},
    "simultaneous_av_recorder": {"description": "Prepara captura coordenada de câmera e áudio somente sob comando explícito; não altera o pipeline de voz do Rafael.", "triggers": ["grave webcam e áudio", "capture câmera e áudio"], "steps": [{"action":"event","event":"manual","handler":"simultaneous_av_recorder","config":{}}]},
    "intelligent_recorder": {"description": "Grava tela, microfone e áudio do computador e gera um relatório local de destaques.", "triggers": ["comece a gravar", "gravação inteligente", "grave minha tela com audio"], "steps": [{"action":"event","event":"manual","handler":"intelligent_recorder","config":{}}]},
    "cloud_integration_trigger": {"description": "Executa integrações externas somente sob gatilho configurado e com endpoint permitido; não envia dados privados sem confirmação.", "triggers": ["consulte uma API externa", "ative integração com clima"], "steps": [{"action":"event","event":"manual","handler":"cloud_integration_trigger","config":{}}]},
    "proactive_system_sentinel": {"description": "Ativa o carregador proativo para monitorar recursos e eventos críticos do Windows e acordar o runtime de skills.", "triggers": ["ative o sentinela proativo", "monitore o sistema sozinho"], "steps": [{"action":"event","event":"manual","handler":"proactive_system_sentinel","config":{}}]},
    "arduino_serial_gateway": {"description": "Conecta e consulta dispositivos Arduino/ESP por porta serial USB sem abrir portas automaticamente.", "triggers": ["conecte ao sensor da bancada", "abra a porta serial", "liste portas COM"], "steps": [{"action":"event","event":"manual","handler":"arduino_serial_gateway","config":{}}]},
    "iot_physical_trigger": {"description": "Envia um comando serial confirmado para acionar uma saída física como relé, luz ou motor.", "triggers": ["ligue a bancada de testes", "acione o relé", "mande o pulso ao Arduino"], "steps": [{"action":"event","event":"manual","handler":"iot_physical_trigger","config":{}}]},
    "peripheral_health_ping": {"description": "Consulta portas seriais e câmeras para verificar se os periféricos estão respondendo.", "triggers": ["verifique a conexão com os periféricos", "teste meus sensores", "ping nos periféricos"], "steps": [{"action":"event","event":"manual","handler":"peripheral_health_ping","config":{}}]},
    "web_bridge_navigator": {"description": "Usa o navegador já existente do Rafael para abrir, navegar e extrair dados, respeitando as confirmações do controlador de navegador.", "triggers": ["navegue até", "abra a página e procure", "extraia dados da página"], "steps": [{"action":"event","event":"manual","handler":"web_bridge_navigator","config":{}}]},
    "background_cron_engine": {"description": "Agenda tarefas locais com um único worker leve e persistente, sem criar workers por tarefa.", "triggers": ["agende isso para amanhã", "execute todo dia às", "crie uma rotina automática"], "steps": [{"action":"event","event":"manual","handler":"background_cron_engine","config":{}}]},
    "swarm_specialist_orchestrator": {"description": "Divide uma tarefa complexa em especialistas declarativos e entrega um plano coordenado sem multiplicar processos de IA desnecessários.", "triggers": ["divida essa tarefa entre especialistas", "use vários especialistas", "coordene agentes"], "steps": [{"action":"event","event":"manual","handler":"swarm_specialist_orchestrator","config":{}}]},
    "semantic_memory_vault": {"description": "Consulta o cofre de memória local e indexado pelo usuário para recuperar contexto de conversas e documentos.", "triggers": ["o que conversamos sobre", "procure na minha memória", "consulte o cofre de memória"], "steps": [{"action":"event","event":"manual","handler":"semantic_memory_vault","config":{}}]},
    "offline_agent_core": {"description": "Consulta a disponibilidade do backend local e mantém funções essenciais sem depender de internet quando o backend local estiver configurado.", "triggers": ["funcione offline", "verifique o modo local", "ative o modo offline"], "steps": [{"action":"event","event":"manual","handler":"offline_agent_core","config":{}}]},
    "autonomous_script_executor": {"description": "Agenda um script local permitido para execução posterior, sempre com confirmação e dentro de raízes locais autorizadas.", "triggers": ["execute meu script de manutenção à noite", "agende o script de manutenção"], "steps": [{"action":"event","event":"manual","handler":"autonomous_script_executor","config":{}}]},
    "dependency_shield_scanner": {"description": "Audita dependências Python ou Node antes de aceitar uma rotina de instalação/atualização.", "triggers": ["verifique vulnerabilidades antes da instalação", "audite minhas dependências"], "steps": [{"action":"event","event":"manual","handler":"dependency_shield_scanner","config":{}}]},
    "thermal_governor_active": {"description": "Consulta telemetria térmica quando disponível e sinaliza pausa de tarefas opcionais sob superaquecimento.", "triggers": ["verifique a temperatura", "proteja o PC de superaquecimento", "monitore temperatura"], "steps": [{"action":"event","event":"resourceAnomaly","handler":"thermal_governor_active","config":{"threshold_c":85}}]},
    "waitable_timer_wakeup": {"description": "Programa um waitable timer Win32 para um horário futuro, sem afirmar que o firmware/S0 da máquina permitirá acordar do sono.", "triggers": ["acorde o PC mais tarde", "programe um despertar", "acorde o computador de madrugada"], "steps": [{"action":"event","event":"manual","handler":"waitable_timer_wakeup","config":{}}]},
    "unauthorized_login_sentinel": {"description": "Classifica tentativas de login falhas e prepara um alerta defensivo sem bloquear rede ou usar webcam automaticamente.", "triggers": ["monitore tentativas de login", "avise sobre logins suspeitos"], "steps": [{"action":"event","event":"securityEvent","handler":"unauthorized_login_sentinel","config":{}}]},
    "process_failure_agent": {"description": "Transforma falhas de processos e logs em diagnósticos curtos e prompts de correção sem reiniciar aplicativos automaticamente.", "triggers": ["se o programa travar", "diagnostique a falha do VS Code", "acompanhe falhas de processo"], "steps": [{"action":"event","event":"systemHealth","handler":"process_failure_agent","config":{}}]},
    "bluetooth_proximity_lock": {"description": "Consulta proximidade Bluetooth quando a plataforma fornece o dado e exige confirmação antes de qualquer bloqueio.", "triggers": ["verifique se meu celular está perto", "bloqueie quando eu me afastar"], "steps": [{"action":"event","event":"manual","handler":"bluetooth_proximity_lock","config":{}}]},
    "wifi_adapter_sensing": {"description": "Monitora conectividade e latência do gateway local; não interpreta RSSI como presença humana nem captura tráfego.", "triggers": ["verifique minha conexão wifi", "monitore a rede"], "steps": [{"action":"event","event":"manual","handler":"wifi_adapter_sensing","config":{}}]},
    "gui_context_extractor": {"description": "Extrai texto de uma captura fornecida pelo usuário com OCR opcional e leve.", "triggers": ["leia o erro da janela", "extraia o texto da tela"], "steps": [{"action":"event","event":"manual","handler":"gui_context_extractor","config":{}}]},
    "local_email_digest": {"description": "Consulta assuntos de e-mails não lidos em modo somente leitura através da configuração IMAP existente.", "triggers": ["resuma meus emails", "veja meus emails não lidos"], "steps": [{"action":"event","event":"manual","handler":"local_email_digest","config":{}}]},
    "usb_event_guard": {"description": "Reage à inserção de um USB com uma checagem defensiva e não executa scripts arbitrários.", "triggers": ["monitore USB", "quando eu conectar um pendrive", "vigie inserções de USB"], "steps": [{"action":"event","event":"usbInserted","handler":"usb_event_security","config":{}}]},
    "resource_hardware_guardian": {
        "description": "Protege CPU/RAM e temperatura, entrando em baixo consumo quando a carga do host fica crítica.",
        "triggers": ["proteja meu PC", "reduza seu consumo", "modo proteção térmica"],
        "steps": [{"action":"event","event":"resourceAnomaly","handler":"resource_hardware_guardian","config":{"threshold_c":85}}],
    },
    "background_low_power_mode": {"description": "Mantém o Rafael ativo em segundo plano com baixo consumo, pausando HUD e polling visual contínuo sem alterar áudio ou microfone.", "triggers": ["fique em segundo plano", "ative o modo segundo plano", "trabalhe em segundo plano", "economize memória e cpu"], "steps": [{"action":"event","event":"manual","handler":"background_mode","config":{}}]},
    "ifb_site_change_monitor": {"description": "Monitora periodicamente a página pública do IFB Campus Brasília e detecta novas publicações sem coletar credenciais ou executar automação na página.", "triggers": ["verifique se tem coisa nova no site do IFB", "monitore o site do IFB", "me avise quando houver novidade no IFB"], "steps": [{"action":"event","event":"manual","handler":"ifb_site_change_monitor","config":{}}]},

}
