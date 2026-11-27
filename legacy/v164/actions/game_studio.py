"""Estúdio leve de planejamento e prototipagem de jogos.

Gera artefatos Markdown e esqueletos de código para um projeto informado pelo
usuário. Não executa scripts, não instala engines, não injeta input em jogos e não
produz áudio/animação automaticamente. Ações de gravação exigem confirmed=true.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_MAX_TEXT = 2600
_MAX_LIST = 30
_ENGINES = {"godot", "unity", "unreal", "phaser", "babylon", "babylon.js", "blender", "generic"}


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _list(value: Any, default: list[str] | None = None) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return default or []
    return [_clean(item, 240) for item in value[:_MAX_LIST] if _clean(item)]


def _slug(value: Any) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]+", "-", _clean(value, 80).lower()).strip("-")
    return value or "projeto-jogo"


def _project_dir(args: dict[str, Any]) -> Path:
    raw = _clean(args.get("project_path") or args.get("workspace_path"), 500)
    path = Path(raw).expanduser() if raw else (_ROOT / "memory" / "game_studio" / _slug(args.get("game_name") or args.get("title")))
    return path.resolve()


def _engine(value: Any) -> str:
    item = _clean(value or "generic", 30).lower()
    return item if item in _ENGINES else "generic"


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="game_studio_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def _header(title: str, args: dict[str, Any]) -> str:
    name = _clean(args.get("game_name") or args.get("title") or "Projeto sem título", 180)
    genre = _clean(args.get("genre") or "aventura", 100)
    engine = _engine(args.get("engine"))
    return f"# {title} — {name}\n\n- **Gênero:** {genre}\n- **Engine alvo:** {engine}\n- **Escopo:** planejamento local; nenhum código foi executado.\n\n"


def _narrative(args: dict[str, Any]) -> str:
    premise = _clean(args.get("premise") or args.get("concept") or "Uma ameaça altera o equilíbrio do mundo e força o protagonista a escolher o preço da mudança.", 1000)
    themes = _list(args.get("themes"), ["identidade", "sacrifício", "consequências"])
    acts = _list(args.get("acts"), ["Descoberta e chamado", "Confronto e revelação", "Escolha e consequência"])
    return _header("Bíblia narrativa", args) + f"## Premissa\n{premise}\n\n## Temas\n" + "\n".join(f"- {x}" for x in themes) + "\n\n## Estrutura em atos\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(acts, 1)) + "\n\n## Perguntas de consistência\n- O que o protagonista quer e por que não consegue obter isso facilmente?\n- Qual preço cada vitória cobra?\n- Que evidência prepara a revelação sem antecipá-la?\n- Como o final transforma o mundo e o personagem?\n"


def _trilogy(args: dict[str, Any]) -> str:
    base = _clean(args.get("premise") or args.get("concept") or "Uma civilização enfrenta uma ameaça que atravessa gerações.", 800)
    titles = _list(args.get("titles"), ["O Despertar", "A Ruptura", "O Último Pacto"])
    return _header("Plano de trilogia", args) + f"## Arco geral\n{base}\n\n" + "\n\n".join(f"### Volume {i}: {title}\n- **Função:** {['apresentar o conflito e a promessa do mundo', 'revelar o custo e dividir as alianças', 'resolver o conflito sem apagar as consequências'][min(i-1, 2)]}\n- **Virada:** defina uma revelação que reinterprete o volume anterior.\n- **Gancho:** deixe uma pergunta concreta para o próximo volume." for i, title in enumerate(titles[:3], 1)) + "\n"


def _characters(args: dict[str, Any]) -> str:
    names = _list(args.get("characters"), ["Protagonista", "Aliado", "Rival", "Antagonista"])
    return _header("Elenco de personagens", args) + "\n\n".join(f"## {name}\n- **Desejo:** \n- **Medo:** \n- **Contradição:** \n- **Habilidade e limite:** \n- **Relação com o conflito:** \n- **Arco:** começa em ___ e termina entendendo ___\n- **Cenas de prova:** 1. ___  2. ___  3. ___" for name in names) + "\n"


def _battles(args: dict[str, Any]) -> str:
    systems = _list(args.get("battle_systems"), ["duelo tático", "batalha em grupo", "confronto de chefe"])
    return _header("Sistema de batalhas", args) + "## Princípios\n- Toda habilidade deve ter função, custo, resposta e oportunidade de contra-ataque.\n- A dificuldade deve ensinar antes de punir.\n- Vitória não deve depender apenas de números maiores.\n\n## Encontros\n" + "\n".join(f"### {name}\n- **Objetivo:** \n- **Telegráficos visuais/sonoros:** \n- **Fases:** \n- **Fraqueza legível:** \n- **Recompensa:** \n- **Teste de acessibilidade:** opção de reduzir velocidade, tremor e flashes." for name in systems) + "\n"


def _animation(args: dict[str, Any]) -> str:
    style = _clean(args.get("animation_style") or "2D com poses legíveis", 200)
    return _header("Plano de animação", args) + f"## Direção\n{style}\n\n## Lista mínima\n- Idle, caminhada, corrida e parada.\n- Ataque antecipação → ação → recuperação.\n- Dano, queda, vitória e interação.\n- Transições sem estalos; priorize poucos frames bem escolhidos em PCs fracos.\n\n## Checklist técnico\n- Nomeie clips com `personagem_acao_estado`.\n- Defina ponto de origem e hitbox por estado.\n- Separe animação visual da lógica de dano.\n- Teste em 30 e 60 FPS; não dependa de frame rate para calcular movimento.\n"


def _music(args: dict[str, Any]) -> str:
    mood = _clean(args.get("mood") or "aventura melancólica", 200)
    return _header("Plano musical e sonoro", args) + f"## Direção\n- **Clima:** {mood}\n- **Instrumentação sugerida:** escolha 2–4 elementos para manter identidade.\n- **Motivo principal:** 3–5 notas que possam aparecer em versões de exploração, tensão e vitória.\n\n## Faixas\n- Tema do menu: curto, em loop, sem começo abrupto.\n- Exploração: camada de base + variação por região.\n- Batalha: pulso claro, sem mascarar alertas importantes.\n- Chefe: contraste e espaço para efeitos.\n- Vitória/derrota: duração curta e transição limpa.\n\n## Prompt ou briefing de composição\nCrie uma trilha original para um jogo de {mood}, sem copiar melodias existentes, com versões em loop, stems separados e licença definida antes da distribuição.\n"


def _programming(args: dict[str, Any]) -> str:
    engine = _engine(args.get("engine"))
    title = _clean(args.get("system") or args.get("feature") or "sistema de batalha", 180)
    snippets = {
        "godot": "extends Node\n\n@export var cooldown_seconds := 1.0\nvar _cooldown := 0.0\n\nfunc _process(delta: float) -> void:\n    _cooldown = max(0.0, _cooldown - delta)\n\nfunc try_use() -> bool:\n    if _cooldown > 0.0:\n        return false\n    _cooldown = cooldown_seconds\n    return true\n",
        "unity": "using UnityEngine;\n\npublic sealed class CooldownSystem : MonoBehaviour\n{\n    [SerializeField] private float cooldownSeconds = 1f;\n    private float cooldown;\n    private void Update() => cooldown = Mathf.Max(0f, cooldown - Time.deltaTime);\n    public bool TryUse() { if (cooldown > 0f) return false; cooldown = cooldownSeconds; return true; }\n}\n",
        "phaser": "export class CooldownSystem {\n  private cooldown = 0;\n  constructor(private readonly seconds = 1) {}\n  update(delta: number) { this.cooldown = Math.max(0, this.cooldown - delta); }\n  tryUse() { if (this.cooldown > 0) return false; this.cooldown = this.seconds; return true; }\n}\n",
        "babylon.js": "export class CooldownSystem {\n  private cooldown = 0;\n  constructor(private readonly seconds = 1) {}\n  update(deltaSeconds: number) { this.cooldown = Math.max(0, this.cooldown - deltaSeconds); }\n  tryUse(): boolean { if (this.cooldown > 0) return false; this.cooldown = this.seconds; return true; }\n}\n",
    }
    code = snippets.get(engine, "# Pseudocódigo seguro\nclass CooldownSystem:\n    def update(self, delta):\n        self.cooldown = max(0, self.cooldown - delta)\n\n    def try_use(self):\n        if self.cooldown > 0:\n            return False\n        self.cooldown = 1.0\n        return True\n")
    return _header("Especificação de programação", args) + f"## Sistema\n{title}\n\n## Regras\n- A lógica é independente do frame rate.\n- Entrada, animação, dano e áudio devem ser eventos separados.\n- Valide valores e trate estados inválidos.\n\n## Esqueleto para {engine}\n```text\n{code}```\n"


def _full(args: dict[str, Any]) -> dict[str, str]:
    return {"narrative.md": _narrative(args), "trilogy.md": _trilogy(args), "characters.md": _characters(args), "battles.md": _battles(args), "animation.md": _animation(args), "music.md": _music(args), "programming.md": _programming(args)}


def game_studio(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 40).lower()
    if action == "status":
        return {"ok": True, "local_only": True, "actions": ["preview", "save", "narrative", "trilogy", "characters", "battles", "animation", "music", "programming", "full_blueprint"], "engines": sorted(_ENGINES), "message": "O estúdio cria documentos e esqueletos; não executa código nem gera mídia automaticamente."}
    if action in {"preview", "full_blueprint"}:
        artifacts = _full(args)
        return {"ok": True, "preview_only": True, "project": _clean(args.get("game_name") or args.get("title") or "Projeto sem título", 180), "artifacts": {name: content[:_MAX_TEXT] for name, content in artifacts.items()}, "message": "Prévia pronta; nenhum arquivo foi gravado."}
    if action in {"save", "generate", "export"}:
        if not bool(args.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": "Gravar a bíblia do jogo exige confirmed=true."}
        artifacts = _full(args)
        directory = _project_dir(args) / "design"
        for name, content in artifacts.items():
            _write(directory / name, content)
        return {"ok": True, "saved": True, "directory": str(directory), "files": sorted(artifacts), "message": "Bíblia do jogo salva localmente. Código e mídia não foram executados."}
    mapping = {"narrative": _narrative, "story": _narrative, "trilogy": _trilogy, "characters": _characters, "cast": _characters, "battles": _battles, "combat": _battles, "animation": _animation, "music": _music, "audio": _music, "programming": _programming, "code": _programming}
    builder = mapping.get(action)
    if builder is None:
        return {"ok": False, "message": "Ação inválida. Use preview, save, narrative, trilogy, characters, battles, animation, music ou programming."}
    return {"ok": True, "preview_only": True, "artifact": builder(args), "message": "Artefato gerado em prévia; nada foi gravado."}


__all__ = ["game_studio"]
