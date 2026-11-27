"""Catálogo de ferramentas com carregamento preguiçoso por domínio.

O catálogo completo continua compatível com ``from core.tool_catalog import
TOOL_DECLARATIONS``, mas não é importado no startup. O modo de voz rápido usa
``get_fast_declarations()`` e carrega apenas os 20 schemas essenciais.
"""
from __future__ import annotations

import importlib
from typing import Iterable


class _LazyModuleRef(str):
    """String-compatible lazy module reference with attribute access.

    Keeps the manifest cheap while preserving compatibility with older code
    that accessed ``DOMAIN_MODULES[name].TOOL_DECLARATIONS`` directly.
    """
    def _module(self):
        return importlib.import_module(str(self))

    def __getattr__(self, name):
        return getattr(self._module(), name)


DOMAIN_MODULES = {
    "system_and_security": _LazyModuleRef("core.tool_catalog.system_and_security"),
    "communication_and_connectivity": _LazyModuleRef("core.tool_catalog.communication_and_connectivity"),
    "media_and_games": _LazyModuleRef("core.tool_catalog.media_and_games"),
    "productivity_and_knowledge": _LazyModuleRef("core.tool_catalog.productivity_and_knowledge"),
    "dev_and_data": _LazyModuleRef("core.tool_catalog.dev_and_data"),
    "agents_and_orchestration": _LazyModuleRef("core.tool_catalog.agents_and_orchestration"),
}
DOMAINS = tuple(DOMAIN_MODULES)

# Manifest pequeno: permite filtrar sem carregar os módulos dos domínios.
TOOL_DOMAINS = {
    'capability_status': 'dev_and_data',
    'file_controller': 'dev_and_data',
    'code_helper': 'dev_and_data',
    'programming_mentor': 'dev_and_data',
    'technology_mentor': 'dev_and_data',
    'dev_agent': 'dev_and_data',
    'app_builder': 'dev_and_data',
    'file_processor': 'dev_and_data',
    'spreadsheet_pipeline': 'dev_and_data',
    'student_spreadsheet': 'dev_and_data',
    'student_activity_audit': 'dev_and_data',
    'student_import': 'dev_and_data',
    'rafael_engine_v2': 'agents_and_orchestration',
    'super_agent': 'agents_and_orchestration',
    'agent_orchestrator': 'agents_and_orchestration',
    'income_advisor': 'productivity_and_knowledge',
    'finance_info': 'productivity_and_knowledge',
    'context_capsule': 'productivity_and_knowledge',
    'knowledge_vault': 'productivity_and_knowledge',
    'daily_planner': 'productivity_and_knowledge',
    'study_coach': 'productivity_and_knowledge',
    'project_organizer': 'productivity_and_knowledge',
    'academic_workspace': 'productivity_and_knowledge',
    'database_expert': 'productivity_and_knowledge',
    'github_research': 'dev_and_data',
    'show_image': 'media_and_games',
    'route_planner': 'productivity_and_knowledge',
    'research_dossier': 'productivity_and_knowledge',
    'reminder': 'productivity_and_knowledge',
    'research_report': 'productivity_and_knowledge',
    'quick_notepad': 'productivity_and_knowledge',
    'flight_finder': 'productivity_and_knowledge',
    'live_context': 'productivity_and_knowledge',
    'speech_coach': 'productivity_and_knowledge',
    'debate_simulator': 'productivity_and_knowledge',
    'decision_matrix': 'productivity_and_knowledge',
    'first_principles_decon': 'productivity_and_knowledge',
    'save_memory': 'productivity_and_knowledge',
    'intelligent_recorder': 'communication_and_connectivity',
    'background_mode': 'communication_and_connectivity',
    'nead_student_monitor': 'communication_and_connectivity',
    'site_change_monitor': 'communication_and_connectivity',
    'rafael_command_center': 'communication_and_connectivity',
    'email_digest': 'communication_and_connectivity',
    'morning_mode': 'communication_and_connectivity',
    'mobile_companion': 'communication_and_connectivity',
    'connected_assistance': 'communication_and_connectivity',
    'open_app': 'communication_and_connectivity',
    'web_search': 'communication_and_connectivity',
    'weather_report': 'communication_and_connectivity',
    'send_message': 'communication_and_connectivity',
    'conversation_delegate': 'communication_and_connectivity',
    'browser_control': 'communication_and_connectivity',
    'quick_search': 'communication_and_connectivity',
    'delivery_tracker': 'communication_and_connectivity',
    'capability_evolution': 'system_and_security',
    'plugin_loader': 'system_and_security',
    'advanced_operations': 'system_and_security',
    'plugin_manager': 'system_and_security',
    'home_assistant': 'system_and_security',
    'home_assistant_http': 'system_and_security',
    'secure_leave': 'system_and_security',
    'security_sentinel': 'system_and_security',
    'local_sentinel': 'system_and_security',
    'local_operations_center': 'system_and_security',
    'idle_automations': 'system_and_security',
    'identity_settings': 'system_and_security',
    'wifi_sensing': 'system_and_security',
    'startup_monitor': 'system_and_security',
    'system_maintenance': 'system_and_security',
    'resource_telemetry': 'system_and_security',
    'windows_autopilot': 'system_and_security',
    'usb_event_security': 'system_and_security',
    'system_status': 'system_and_security',
    'performance_profile': 'system_and_security',
    'resource_monitor': 'system_and_security',
    'work_mode': 'system_and_security',
    'context_layout': 'system_and_security',
    'close_camera': 'system_and_security',
    'computer_settings': 'system_and_security',
    'power_control': 'system_and_security',
    'skill_manager': 'system_and_security',
    'evolution_manager': 'system_and_security',
    'voice_rearm': 'system_and_security',
    'desktop_control': 'system_and_security',
    'computer_control': 'system_and_security',
    'screen_vision': 'system_and_security',
    'pc_audio': 'system_and_security',
    'agent_memory': 'productivity_and_knowledge',
    'agent_skills': 'productivity_and_knowledge',
    'scheduled_task': 'productivity_and_knowledge',
    'autonomous_goal': 'productivity_and_knowledge',
    'daily_life': 'productivity_and_knowledge',
    'minecraft_bot': 'media_and_games',
    'game_buddy': 'media_and_games',
    'proactive_helper': 'productivity_and_knowledge',
    'work_toolkit': 'productivity_and_knowledge',
    'autostart': 'system_and_security',
    'ias_stark': 'system_and_security',
    'chamar_agente': 'system_and_security',
    'escrever': 'productivity_and_knowledge',
    'mente': 'system_and_security',
    'phone_control': 'system_and_security',
    'rotinas': 'productivity_and_knowledge',
    'leisure_hub': 'media_and_games',
    'manage_monitor': 'system_and_security',
    'bluetooth_control': 'system_and_security',
    'automation_extras': 'system_and_security',
    'power_monitor': 'system_and_security',
    'session_continuity': 'system_and_security',
    'audio_routing': 'system_and_security',
    'mobile_handoff': 'system_and_security',
    'system_audio_capture': 'system_and_security',
    'security_guardian': 'system_and_security',
    'shutdown_rafael': 'system_and_security',
    'light_automations': 'system_and_security',
    'media_tools': 'media_and_games',
    'content_creator': 'media_and_games',
    'game_workspace': 'media_and_games',
    'game_development': 'media_and_games',
    'game_studio': 'media_and_games',
    'game_media': 'media_and_games',
    'game_environment': 'media_and_games',
    'minecraft_studio': 'media_and_games',
    'game_production': 'media_and_games',
    'game_profiles': 'media_and_games',
    'face_registry': 'media_and_games',
    'youtube_video': 'media_and_games',
    'screen_process': 'media_and_games',
    'game_updater': 'media_and_games',
}

def _load_domain(domain: str):
    try:
        module_name = DOMAIN_MODULES[domain]
    except KeyError:
        raise KeyError(f"Domínio de ferramenta desconhecido: {domain}") from None
    return importlib.import_module(module_name)

def get_declarations(domains: Iterable[str] | None = None) -> list[dict]:
    """Carrega somente os domínios solicitados."""
    selected = DOMAINS if domains is None else tuple(domains)
    result: list[dict] = []
    for domain in selected:
        result.extend(getattr(_load_domain(domain), "TOOL_DECLARATIONS", ()))
    return result

def get_declarations_by_names(names: Iterable[str]) -> list[dict]:
    """Carrega apenas os domínios necessários e filtra pelos nomes pedidos."""
    wanted = {str(name) for name in names}
    if not wanted:
        return []
    grouped: dict[str, set[str]] = {}
    for name in wanted:
        domain = TOOL_DOMAINS.get(name)
        if domain:
            grouped.setdefault(domain, set()).add(name)
    result: list[dict] = []
    for domain, domain_names in grouped.items():
        for declaration in getattr(_load_domain(domain), "TOOL_DECLARATIONS", ()):
            if declaration.get("name") in domain_names:
                result.append(declaration)
    return result

def get_fast_declarations() -> list[dict]:
    """Catálogo fixo e pequeno para voz; não importa o catálogo completo."""
    from .fast_voice import TOOL_DECLARATIONS
    return list(TOOL_DECLARATIONS)

def __getattr__(name: str):
    # Compatibilidade retroativa sem custo de startup.
    if name == "TOOL_DECLARATIONS":
        return get_declarations()
    raise AttributeError(name)

__all__ = ["TOOL_DECLARATIONS", "DOMAINS", "DOMAIN_MODULES", "TOOL_DOMAINS",
           "get_declarations", "get_declarations_by_names", "get_fast_declarations"]
