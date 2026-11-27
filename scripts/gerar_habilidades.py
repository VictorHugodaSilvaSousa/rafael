"""Gera docs/habilidades.md a partir do catálogo de ferramentas do assistente (legacy/v164/core/tool_catalog).

Uso (na raiz do repositório, com o Python do ambiente do assistente):
    legacy/v164/.venv/Scripts/python.exe scripts/gerar_habilidades.py
"""
from __future__ import annotations

import importlib
import os
import pkgutil
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "legacy" / "v164"
TITLES = {
    "agents_and_orchestration": ("Agentes e orquestração", "Planejam e executam tarefas compostas, em etapas e em paralelo."),
    "communication_and_connectivity": ("Comunicação, web e conectividade", "Web, e-mail, mensagens, monitores de sites e ponte com o celular."),
    "dev_and_data": ("Programação, arquivos e dados", "Código, arquivos, planilhas, mentoria técnica e pesquisa no GitHub."),
    "media_and_games": ("Mídia e jogos", "Imagens, vídeo, criação de jogos, mods e copiloto de jogo."),
    "productivity_and_knowledge": ("Produtividade e conhecimento", "Escrita, estudo, planejamento, memória, pesquisa profunda e decisões."),
    "system_and_security": ("Sistema, segurança e automação", "Controle do computador, celular Android, monitoramento, segurança defensiva e a equipe de IAs."),
}


def first_sentence(text: str) -> str:
    flat = " ".join(str(text).split())
    match = re.match(r"(.+?[.!?])(\s|$)", flat)
    sentence = match.group(1) if match else flat
    return (sentence[:170] + "...") if len(sentence) > 170 else sentence


def main() -> int:
    os.chdir(APP)
    sys.path.insert(0, str(APP))
    import core.tool_catalog as package

    sections, total = [], 0
    for module_info in sorted(pkgutil.iter_modules(package.__path__), key=lambda m: m.name):
        if module_info.name.startswith("_") or module_info.name == "fast_voice":
            continue
        module = importlib.import_module(f"core.tool_catalog.{module_info.name}")
        declarations = next((getattr(module, a) for a in dir(module) if isinstance(getattr(module, a), list) and getattr(module, a)
                             and isinstance(getattr(module, a)[0], dict) and "name" in getattr(module, a)[0]), None)
        if not declarations:
            continue
        title, subtitle = TITLES.get(module_info.name, (module_info.name, ""))
        total += len(declarations)
        lines = [f"## {title} ({len(declarations)})", "", subtitle, "", "| Habilidade | O que faz |", "|---|---|"]
        for decl in sorted(declarations, key=lambda d: d["name"]):
            lines.append(f"| `{decl['name']}` | {first_sentence(decl.get('description', '')).replace('|', '/')} |")
        sections.append("\n".join(lines) + "\n")
    header = ["# Habilidades do Rafael", "", f"**{total} habilidades** em {len(sections)} categorias.", "",
              "Lista gerada a partir do catálogo de ferramentas (`legacy/v164/core/tool_catalog/`) por `scripts/gerar_habilidades.py`. Cada habilidade é "
              "uma ferramenta que o modelo pode pedir; **quem decide se ela roda é o código do Rafael**: ferramentas sensíveis passam pela aprovação humana "
              "(veja o README).", ""]
    footer = ["As habilidades da equipe de IAs (`ias_stark`, `chamar_agente`) e o maestro/esquadrões são descritas no README.", ""]
    (ROOT / "docs" / "habilidades.md").write_text("\n".join(header + sections + footer), encoding="utf-8", newline="\n")
    print("habilidades:", total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
