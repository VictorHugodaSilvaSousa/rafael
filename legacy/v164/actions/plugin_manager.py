"""Gerenciador local de plugins declarativos para o Rafael.

Plugins são arquivos Python confiados pelo usuário. A descoberta nunca executa o
arquivo: o manifesto ``PLUGIN`` é lido por AST. Somente um plugin habilitado e
acionado explicitamente é importado, e qualquer falha é convertida em estado
``QUEBRADO`` sem interromper o núcleo.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PLUGINS_DIR = BASE_DIR / "plugins"
STATE_PATH = BASE_DIR / "memory" / "plugin_state.json"
MAX_PLUGINS = 30
_NAME = re.compile(r"^[a-z][a-z0-9_]{2,47}$")


def _state() -> dict:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save_state(data: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _core_names() -> set[str]:
    from core.tool_catalog import TOOL_DECLARATIONS
    return {str(item.get("name", "")) for item in TOOL_DECLARATIONS}


def _literal_manifest(path: Path) -> dict:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PLUGIN" for t in node.targets):
            value = ast.literal_eval(node.value)
            if isinstance(value, dict):
                return value
    raise ValueError("Declare PLUGIN como dicionário literal.")


def _validate_manifest(manifest: dict, core_names: set[str]) -> tuple[str, list[dict]]:
    plugin_id = str(manifest.get("id", "")).strip().lower()
    if not _NAME.fullmatch(plugin_id):
        raise ValueError("id inválido; use letras minúsculas, números e sublinhado.")
    if plugin_id in core_names:
        raise ValueError("id conflita com ferramenta principal.")
    tools = manifest.get("tools", [])
    if not isinstance(tools, list) or not tools or len(tools) > 8:
        raise ValueError("declare de 1 a 8 ferramentas.")
    checked = []
    seen = set(core_names)
    for tool in tools:
        if not isinstance(tool, dict):
            raise ValueError("ferramenta inválida.")
        name = str(tool.get("name", "")).strip().lower()
        if not _NAME.fullmatch(name) or name in seen:
            raise ValueError("nome de ferramenta inválido ou em conflito.")
        params = tool.get("parameters", {"type": "OBJECT", "properties": {}})
        if not isinstance(params, dict) or params.get("type") != "OBJECT" or not isinstance(params.get("properties", {}), dict):
            raise ValueError("parameters deve ser um OBJECT com properties.")
        seen.add(name)
        checked.append({"name": name, "description": str(tool.get("description", ""))[:500], "parameters": params})
    return plugin_id, checked


def discover_plugins() -> dict:
    PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    state, core_names, items = _state(), _core_names(), []
    for path in sorted(PLUGINS_DIR.glob("*.py"))[:MAX_PLUGINS]:
        if path.name.startswith("_"):
            continue
        try:
            manifest = _literal_manifest(path)
            plugin_id, tools = _validate_manifest(manifest, core_names)
            enabled = bool(state.get(plugin_id, {}).get("enabled", manifest.get("enabled", False)))
            items.append({"id": plugin_id, "name": str(manifest.get("name", plugin_id))[:80], "status": "ATIVO" if enabled else "DESLIGADO", "enabled": enabled, "tools": [t["name"] for t in tools], "description": str(manifest.get("description", ""))[:240], "file": path.name})
            core_names.update(t["name"] for t in tools)
        except Exception as exc:
            items.append({"id": path.stem, "name": path.stem, "status": "QUEBRADO", "enabled": False, "tools": [], "error": str(exc)[:240], "file": path.name})
    return {"ok": True, "plugins": items, "note": "Plugins não são carregados nem enviados ao Live automaticamente."}


def set_plugin_enabled(plugin_id: str, enabled: bool, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "Ativar ou desativar um plugin exige confirmação explícita."}
    listed = {item["id"]: item for item in discover_plugins()["plugins"]}
    item = listed.get(str(plugin_id).strip().lower())
    if not item or item["status"] == "QUEBRADO":
        return {"ok": False, "error": "Plugin não encontrado ou quebrado."}
    data = _state(); data[item["id"]] = {"enabled": bool(enabled)}; _save_state(data)
    return {"ok": True, "id": item["id"], "enabled": bool(enabled)}


def plugin_action(action: str, args: dict) -> dict:
    action = str(action or "list").strip().lower()
    if action in {"list", "status"}:
        return discover_plugins()
    if action in {"enable", "disable"}:
        return set_plugin_enabled(args.get("plugin_id", ""), action == "enable", bool(args.get("confirmed", False)))
    return {"ok": False, "error": "Use list, status, enable ou disable. Plugins de código não executam automaticamente."}
