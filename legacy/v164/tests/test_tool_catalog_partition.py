"""Testes de contrato para o catálogo de ferramentas particionado por domínio.

Não dependem de PyQt6, google-genai, sounddevice etc. — apenas de
core/tool_catalog, que é dado puro (listas de dicts).
"""
from __future__ import annotations

import pytest

from core import tool_catalog

# Ações que alteram arquivos, executam comandos ou tocam hardware/rede
# físico e por isso DEVEM expor "confirmed" no schema de parâmetros,
# conforme a diretriz de confirmação explícita do projeto Rafael.
_MUST_CONFIRM = {
    "file_controller",
    "desktop_control",
    "code_helper",
    "dev_agent",
    "app_builder",
    "windows_autopilot",
    "usb_event_security",
    "plugin_loader",
    "plugin_manager",
    "capability_evolution",
    "evolution_manager",
    "bluetooth_control",
    "power_control",
    "power_monitor",
    "secure_leave",
    "security_sentinel",
    "local_sentinel",
    "local_operations_center",
    "home_assistant",
    "home_assistant_http",
    "spreadsheet_pipeline",
    "student_spreadsheet",
    "student_import",
    "rafael_engine_v2",
    "super_agent",
    "agent_orchestrator",
}


def test_all_domains_are_registered():
    assert set(tool_catalog.DOMAINS) == set(tool_catalog.DOMAIN_MODULES)
    assert len(tool_catalog.DOMAINS) >= 1


def test_no_duplicate_tool_names_across_domains():
    names = [d["name"] for d in tool_catalog.TOOL_DECLARATIONS]
    duplicates = {n for n in names if names.count(n) > 1}
    assert not duplicates, f"Ferramentas duplicadas entre domínios: {duplicates}"


def test_get_declarations_full_matches_all_domains_summed():
    full = tool_catalog.get_declarations()
    summed = []
    for dom in tool_catalog.DOMAINS:
        summed.extend(tool_catalog.DOMAIN_MODULES[dom].TOOL_DECLARATIONS)
    assert [d["name"] for d in full] == [d["name"] for d in summed]


def test_get_declarations_single_domain_is_a_strict_subset():
    dom = tool_catalog.DOMAINS[0]
    subset = tool_catalog.get_declarations([dom])
    full = tool_catalog.get_declarations()
    subset_names = {d["name"] for d in subset}
    full_names = {d["name"] for d in full}
    assert subset_names <= full_names
    assert subset_names  # domínio não pode vir vazio


def test_unknown_domain_raises_keyerror():
    with pytest.raises(KeyError):
        tool_catalog.get_declarations(["dominio_que_nao_existe"])


@pytest.mark.parametrize("name", sorted(_MUST_CONFIRM))
def test_risky_actions_require_confirmation(name):
    by_name = {d["name"]: d for d in tool_catalog.TOOL_DECLARATIONS}
    assert name in by_name, f"Ferramenta '{name}' não encontrada em nenhum domínio"
    props = by_name[name].get("parameters", {}).get("properties", {})
    assert "confirmed" in props, (
        f"'{name}' executa ação sensível mas não expõe 'confirmed' no schema"
    )


def test_every_declaration_has_name_and_description():
    for d in tool_catalog.TOOL_DECLARATIONS:
        assert d.get("name"), f"Ferramenta sem 'name': {d}"
        assert d.get("description"), f"Ferramenta '{d.get('name')}' sem 'description'"
