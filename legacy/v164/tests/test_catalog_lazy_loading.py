from __future__ import annotations
from config_helpers import runtime_source

import importlib
import sys

import pytest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_catalog_is_not_inline_in_main():
    source = runtime_source(ROOT)
    assert "TOOL_DECLARATIONS = [" not in source
    assert "_get_tool_declarations" in source
    assert (ROOT / "core" / "tool_catalog" / "__init__.py").is_file()


def test_catalog_loads_on_demand_and_preserves_tools():
    pytest.importorskip("PyQt6")
    sys.modules.pop("core.tool_catalog", None)
    main = importlib.import_module("main")
    main._TOOL_DECLARATIONS = None
    assert "core.tool_catalog" not in sys.modules
    declarations = main._get_tool_declarations()
    assert len(declarations) >= 60
    names = {item["name"] for item in declarations}
    assert {"media_tools", "content_creator", "app_builder", "programming_mentor"} <= names
    assert "core.tool_catalog" in sys.modules


def test_fast_catalog_does_not_import_full_domains():
    pytest.importorskip("PyQt6")
    for name in list(sys.modules):
        if name == "core.tool_catalog" or name.startswith("core.tool_catalog."):
            sys.modules.pop(name, None)
    main = importlib.import_module("main")
    main._TOOL_DECLARATIONS = None
    fast = main._fast_voice_tool_declarations()
    assert len(fast) == 30  # 20 diretas + screen_vision + pc_audio + 4 do agente + daily_life + chamar_agente + use_skill
    assert "chamar_agente" in {t["name"] for t in fast}
    assert fast[-1]["name"] == "use_skill"
    assert "core.tool_catalog.system_and_security" not in sys.modules
    assert "core.tool_catalog.dev_and_data" not in sys.modules
