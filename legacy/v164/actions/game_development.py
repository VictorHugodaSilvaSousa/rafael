"""Fluxo leve e seguro para criação de jogos, código, animações e mods.

Este módulo não executa código arbitrário, não instala engines e não baixa assets.
Ele cria planos e arquivos iniciais, revisa projetos localmente e oferece modelos
pequenos para Godot, Unity, Blender e jogos web. Execução de builds permanece em
ferramentas separadas e exige confirmação explícita.
"""
from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_ROOT = Path.home() / "Documents" / "RafaelGameProjects"
MAX_SCAN_FILES = 1200
MAX_READ_BYTES = 512_000

SUPPORTED_ENGINES = {"godot", "unity", "unreal", "blender", "babylon", "phaser", "generic"}
_ENGINE_ALIASES = {
    "godot4": "godot",
    "godot 4": "godot",
    "unity3d": "unity",
    "unity 6": "unity",
    "ue4": "unreal",
    "ue5": "unreal",
    "ue 5": "unreal",
    "unreal engine": "unreal",
    "web": "babylon",
    "babylon.js": "babylon",
    "babylonjs": "babylon",
    "babylon js": "babylon",
    "phaser 3": "phaser",
    "phaser.js": "phaser",
    "blender 4": "blender",
    "godot engine": "godot",
    "unreal 5": "unreal",
}

_DANGEROUS_PATTERNS = (
    ("critical", re.compile(r"\bshell\s*=\s*True\b|os\.system\s*\(|subprocess\.[A-Za-z_]+\([^\n]*shell\s*=", re.I), "execução de shell ou processo sem isolamento"),
    ("high", re.compile(r"\beval\s*\(|\bexec\s*\(|powershell[^\n]*(?:-enc|-encodedcommand)|(?:curl|wget)[^\n]*\|", re.I), "execução dinâmica ou download encadeado"),
    ("medium", re.compile(r"\bctypes\b|win32api|interception|sendinput|anti[-_ ]?cheat|bypass", re.I), "API nativa, injeção de input ou possível contorno de proteção"),
)


def _slug(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(value or "").strip()).strip("._-")
    return text[:80] or "rafael_game"


def _single_line(value: str, limit: int = 200) -> str:
    """Normaliza texto de configuração para não quebrar arquivos de engine."""
    text = re.sub(r"\s+", " ", str(value or "").strip())
    return text.replace('"', "'")[:limit]


def _engine(value: str) -> str:
    key = str(value or "generic").strip().lower()
    return _ENGINE_ALIASES.get(key, key if key in SUPPORTED_ENGINES else "generic")


def _resolve_project(raw_path: str = "", project_name: str = "") -> Path:
    if raw_path:
        path = Path(raw_path).expanduser().resolve()
    else:
        path = (DEFAULT_ROOT / _slug(project_name or "rafael_game")).resolve()
    if path == Path(path.anchor):
        raise ValueError("A pasta raiz do sistema não pode ser usada como projeto.")
    return path


def _safe_project_file(root: Path, relative: str) -> Path:
    raw = str(relative or "").strip().replace("\\", "/")
    candidate = Path(raw)
    if not raw or candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"Caminho de projeto inválido: {relative!r}")
    resolved_root = root.resolve()
    target = (resolved_root / candidate).resolve()
    try:
        target.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"O arquivo escaparia da pasta do projeto: {relative!r}") from exc
    return target


def _write_if_missing(root: Path, relative: str, content: str, overwrite: bool = False) -> str:
    target = _safe_project_file(root, relative)
    if target.exists() and not overwrite:
        return f"preservado: {relative}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content.rstrip() + "\n", encoding="utf-8")
    return f"criado: {relative}"


def _header(title: str, description: str, engine: str) -> str:
    stamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    return (
        f"# {title}\n\n"
        f"**Engine:** {engine}\n\n"
        f"**Objetivo:** {_single_line(description) or 'Definir o objetivo do jogo.'}\n\n"
        f"**Gerado em:** {stamp}\n\n"
    )


def _plan_markdown(description: str, engine: str, genre: str, platform: str = "", art_style: str = "") -> str:
    return _header("Plano de desenvolvimento", description, engine) + f"""## Escopo inicial

- Gênero: {genre or 'a definir'}.
- Plataforma-alvo: {platform or 'a definir'}.
- Direção de arte: {art_style or 'a definir'}.
- Primeiro marco: uma cena jogável pequena, mensurável e fácil de testar.
- Regra de baixo consumo: reutilizar objetos, limitar efeitos, evitar polling contínuo e carregar assets sob demanda.

## Arquitetura sugerida

1. **Núcleo de jogo:** estado, regras, entidades e eventos sem depender da interface.
2. **Entrada:** teclado, controle ou toque atrás de uma camada de comandos.
3. **Câmera e apresentação:** separadas das regras para facilitar testes.
4. **Assets e animação:** recursos pequenos, com nomes, escala e licença registrados.
5. **Persistência:** arquivos locais versionados, sem credenciais ou dados pessoais.

## Marcos

- [ ] Criar cena mínima e tela de inicialização.
- [ ] Implementar movimento ou interação principal.
- [ ] Adicionar ciclo de animação idle/walk/action.
- [ ] Criar uma cena de teste reproduzível.
- [ ] Medir FPS, memória e tempo de carregamento.
- [ ] Fazer build apenas depois de revisar logs e confirmar a execução.

## Riscos e verificações

| Risco | Verificação leve |
|---|---|
| Código acoplado à cena | Testar regras sem renderização quando possível |
| Queda de FPS | Perfil de uma cena pequena e contagem de instâncias |
| Asset pesado | Registrar tamanho e formato antes de importar |
| Mod incompatível | Conferir versão, licença e formato oficial do jogo |
| Ação destrutiva | Nunca apagar ou substituir arquivos sem backup e confirmação |

## Limites de segurança

O Rafael não deve burlar DRM, autenticação, anti-cheat, licenças ou sistemas de proteção. Ele pode criar mods para formatos oficiais e ambientes permitidos, gerar patches textuais revisáveis e preparar a estrutura local. Instalação de engine, dependência ou ferramenta requer confirmação explícita.
"""


def _structure_markdown(engine: str) -> str:
    layouts = {
        "godot": """```text
project.godot
scenes/
  main.tscn
scripts/
  main.gd
  player.gd
  animation_controller.gd
assets/
mods/
tests/
```""",
        "unity": """```text
Assets/
  Scenes/
  Scripts/
  Animations/
  Prefabs/
  Art/
Packages/
ProjectSettings/
mods/
tests/
```""",
        "blender": """```text
blend/
scripts/
  create_animation.py
assets/
exports/
mods/
notes/
```""",
        "unreal": """```text
Config/
Content/
  Maps/
  Characters/
  Materials/
  UI/
Source/
  RafaelGame/
    Characters/
    Systems/
mods/
Tests/
```""",
        "babylon": """```text
src/
  game/
  scenes/
  systems/
public/assets/
tests/
package.json
```""",
        "phaser": """```text
src/
  scenes/
  systems/
  entities/
assets/
tests/
package.json
```""",
    }
    tree = layouts.get(engine, "```text\nsrc/\nassets/\ntests/\nmods/\n```")
    return f"# Estrutura sugerida\n\n**Engine:** {engine}\n\n{tree}\n\nCada pasta deve ter uma responsabilidade única. Arquivos gerados pelo Rafael ficam revisáveis e não são executados automaticamente.\n"


def _design_files(description: str, engine: str, genre: str, platform: str = "", art_style: str = "") -> dict[str, str]:
    return {
        "design/GAME_DESIGN.md": f"""# Game Design Document\n\n**Projeto:** Rafael Game\n**Engine:** {engine}
**Gênero:** {genre or 'a definir'}
**Plataforma:** {platform or 'a definir'}
**Direção de arte:** {art_style or 'a definir'}

## Visão\n\n{description or 'Descreva a experiência principal, o público e a plataforma.'}\n\n## Loop principal\n\n1. O jogador inicia uma sessão curta.\n2. Aprende uma regra por interação segura.\n3. Toma uma decisão com consequência visível.\n4. Recebe feedback visual e sonoro.\n5. Desbloqueia o próximo desafio sem exigir carregamento excessivo.\n\n## Critérios de qualidade\n\n- A mecânica principal deve funcionar em uma cena pequena antes de receber conteúdo adicional.\n- Cada sistema deve ter uma forma de teste reproduzível.\n- Assets devem registrar licença, tamanho e origem em `design/ASSETS.md`.\n- O alvo de desempenho deve ser definido por plataforma antes do polimento.\n""",
        "design/CHARACTERS.md": """# Personagens\n\n| Personagem | Função | Silhueta | Estados | Entrada/saída | Regras de animação |\n|---|---|---|---|---|---|\n| Jogador | a definir | forma legível em baixa resolução | idle, walk, run, jump, hit | a definir | transições sem estalos |\n| NPC principal | a definir | contraste com o jogador | idle, talk, react | a definir | fala separada da lógica |\n\n## Âncoras visuais\n\nDefina paleta, proporções, roupa, acessórios e cores de equipe antes de gerar ou importar imagens. Evite depender de texto dentro de sprites.\n""",
        "design/LEVELS.md": """# Mapas e níveis\n\n## Nível 01\n\n- Objetivo: apresentar a mecânica principal em menos de cinco minutos.\n- Entrada: ponto seguro e tutorial opcional.\n- Desafio: uma regra nova por seção.\n- Saída: checkpoint ou transição explícita.\n- Performance: limitar luzes dinâmicas, partículas e entidades simultâneas.\n\n## Checklist de mapa\n\n- [ ] Colisões conferidas.\n- [ ] Caminho principal legível sem depender de texto.\n- [ ] Pontos de respawn testados.\n- [ ] Câmera não atravessa limites.\n- [ ] Assets e licença registrados.\n""",
        "design/ASSETS.md": """# Plano de assets\n\n| Asset | Tipo | Resolução/escala | Formato | Origem/licença | Otimização |\n|---|---|---|---|---|---|\n| Personagem principal | sprite ou modelo | a definir | PNG, GLB ou formato oficial | a definir | atlas/LOD conforme plataforma |\n| Tileset/ambiente | textura ou material | a definir | PNG, JPG ou formato oficial | a definir | atlas e compressão |\n| UI | ícone ou painel | a definir | SVG/PNG | a definir | reutilizar componentes |\n\nPara assets visuais gerados, registre o briefing e a referência visual antes de usar no projeto. Assets grandes não devem ser duplicados no repositório sem necessidade.\n""",
        "design/TEST_PLAN.md": """# Plano de testes\n\n## Smoke test\n\n1. Abrir a cena inicial.\n2. Mover o personagem.\n3. Ativar a mecânica principal.\n4. Reiniciar a cena.\n5. Conferir ausência de erro no console.\n\n## Desempenho\n\n- Medir FPS e tempo de frame em uma cena representativa.\n- Contar entidades, partículas, materiais e luzes ativas.\n- Testar uma configuração Lite com resolução e efeitos reduzidos.\n- Não aumentar o escopo se a cena-base ainda não for estável.\n""",
    }


def _character_files(engine: str) -> dict[str, str]:
    if engine == "godot":
        return {"scripts/character_controller.gd": '''class_name RafaelCharacterController\nextends CharacterBody2D\n\n@export var speed := 220.0\n@export var acceleration := 1200.0\n\nfunc _physics_process(delta: float) -> void:\n    var input_vector := Input.get_vector("move_left", "move_right", "move_up", "move_down")\n    var target := input_vector * speed\n    velocity = velocity.move_toward(target, acceleration * delta)\n    move_and_slide()\n'''}
    if engine == "unity":
        return {"Assets/Scripts/RafaelCharacterController.cs": '''using UnityEngine;\n\npublic sealed class RafaelCharacterController : MonoBehaviour\n{\n    [SerializeField] private float speed = 4f;\n    [SerializeField] private float acceleration = 18f;\n\n    private Vector3 velocity;\n\n    private void Update()\n    {\n        Vector3 input = new Vector3(Input.GetAxisRaw("Horizontal"), 0f, Input.GetAxisRaw("Vertical"));\n        Vector3 target = Vector3.ClampMagnitude(input, 1f) * speed;\n        velocity = Vector3.MoveTowards(velocity, target, acceleration * Time.deltaTime);\n        transform.position += velocity * Time.deltaTime;\n    }\n}\n'''}
    if engine == "unreal":
        return {
            "Source/RafaelGame/RafaelCharacter.h": '''#pragma once\n\n#include "CoreMinimal.h"\n#include "GameFramework/Character.h"\n#include "RafaelCharacter.generated.h"\n\nUCLASS()\nclass RAFAELGAME_API ARafaelCharacter : public ACharacter\n{\n    GENERATED_BODY()\n\npublic:\n    ARafaelCharacter();\n\nprotected:\n    virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;\n\nprivate:\n    void MoveForward(float Value);\n    void MoveRight(float Value);\n};\n''',
            "Source/RafaelGame/RafaelCharacter.cpp": '''#include "RafaelCharacter.h"\n#include "GameFramework/Controller.h"\n\nARafaelCharacter::ARafaelCharacter()\n{\n    PrimaryActorTick.bCanEverTick = false;\n}\n\nvoid ARafaelCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)\n{\n    Super::SetupPlayerInputComponent(PlayerInputComponent);\n    PlayerInputComponent->BindAxis("MoveForward", this, &ARafaelCharacter::MoveForward);\n    PlayerInputComponent->BindAxis("MoveRight", this, &ARafaelCharacter::MoveRight);\n}\n\nvoid ARafaelCharacter::MoveForward(float Value)\n{\n    if (Controller && Value != 0.0f) AddMovementInput(GetActorForwardVector(), Value);\n}\n\nvoid ARafaelCharacter::MoveRight(float Value)\n{\n    if (Controller && Value != 0.0f) AddMovementInput(GetActorRightVector(), Value);\n}\n''',
        }
    if engine == "blender":
        return {"scripts/character_notes.py": '''"""Notas de personagem para um workspace Blender.\n\nEste arquivo é documentação executável apenas após revisão manual dentro do Blender.\n"""\nCHARACTER_STATES = ("idle", "walk", "run", "attack", "hit", "disabled")\n'''}
    return {"src/game/CharacterController.ts": '''export type CharacterState = "idle" | "walk" | "run" | "jump" | "hit";\n\nexport function chooseCharacterState(speed: number, grounded: boolean, hit: boolean): CharacterState {\n  if (hit) return "hit";\n  if (!grounded) return "jump";\n  if (speed > 0.75) return "run";\n  if (speed > 0.05) return "walk";\n  return "idle";\n}\n'''}


def _level_files(engine: str) -> dict[str, str]:
    if engine == "godot":
        return {"scripts/level_manager.gd": '''class_name RafaelLevelManager\nextends Node\n\n@export var checkpoint_id := "start"\nvar completed := false\n\nfunc complete_level() -> void:\n    completed = true\n\nfunc respawn_checkpoint() -> String:\n    return checkpoint_id\n'''}
    if engine == "unity":
        return {"Assets/Scripts/LevelManager.cs": '''using UnityEngine;\n\npublic sealed class LevelManager : MonoBehaviour\n{\n    public string CheckpointId { get; private set; } = "start";\n    public bool Completed { get; private set; }\n\n    public void SetCheckpoint(string id) => CheckpointId = string.IsNullOrWhiteSpace(id) ? "start" : id;\n    public void CompleteLevel() => Completed = true;\n}\n'''}
    if engine == "unreal":
        return {"Source/RafaelGame/Level/LevelDesignNotes.md": "# Level design\n\nUse checkpoints, streaming por seções e colisões simples. Valide cada mapa no editor antes de habilitar builds."}
    return {"src/game/LevelGraph.ts": '''export type LevelNode = { id: string; next: string[]; checkpoint?: boolean };\n\nexport function validateLevelGraph(nodes: LevelNode[]): string[] {\n  const ids = new Set(nodes.map((node) => node.id));\n  return nodes.flatMap((node) => node.next.filter((target) => !ids.has(target)).map((target) => `${node.id}->${target}`));\n}\n'''}


def _performance_files(engine: str) -> dict[str, str]:
    guidance = {
        "godot": "Use renderer Compatibility, nodes sob demanda, sinais em vez de polling e atlases pequenos.",
        "unity": "Use pooling, Profiler, Addressables somente quando necessário e evite alocações por frame.",
        "unreal": "Use LOD, Nanite/Lumen apenas quando o alvo suportar, streaming por nível e perfis no Unreal Insights.",
        "blender": "Use instâncias, coleção de proxies, materiais reutilizados e viewport em modo leve.",
        "babylon": "Importe módulos profundos, use instancing, dispose de meshes e carregamento sob demanda.",
        "phaser": "Reutilize sprites, atlases e cenas pequenas; evite criar objetos dentro do update.",
        "generic": "Meça frame time, memória e contagem de entidades; mantenha a cena inicial pequena.",
    }
    return {"design/PERFORMANCE.md": f"""# Perfil de desempenho\n\n**Engine:** {engine}\n\n{guidance.get(engine, guidance['generic'])}\n\n## Checklist Lite\n\n- [ ] Resolução e escala configuráveis.\n- [ ] Efeitos e partículas com limite.\n- [ ] Texturas e modelos com tamanho registrado.\n- [ ] Sem polling contínuo para eventos que podem ser dirigidos por sinais.\n- [ ] Cena de teste com métricas antes do polimento.\n"""}


def _asset_plan_files(engine: str) -> dict[str, str]:
    return {"design/ASSET_BRIEF.md": f"""# Brief visual de assets\n\n**Engine:** {engine}\n**Uso:** jogo 2D/3D e protótipo de interface.\n**Estilo:** defina uma referência consistente antes de gerar o conjunto.\n\n## Conjunto mínimo\n\n- Uma referência de direção de arte.\n- Um personagem em vista reutilizável.\n- Um tileset ou material de ambiente.\n- Três props de escala comparável.\n- Uma folha de estados de animação.\n- Uma pequena UI de vida, objetivo e pausa.\n\n## Restrições\n\nUse transparência limpa para sprites, uma paleta estável, nomes de arquivos previsíveis e registro de licença. Para web, prefira texturas pequenas, atlas e carregamento sob demanda; para 3D, prefira malhas simples, materiais reutilizados e LOD quando necessário.\n"""}


def _unreal_files(description: str) -> dict[str, str]:
    return {
        "README.md": f"# Rafael Unreal Game\n\nObjetivo: {description or 'Defina o objetivo do projeto.'}\n\nAbra no Unreal Editor e confirme a versão do engine antes de compilar. O scaffold não executa comandos nem instala dependências.\n",
        "RafaelGame.uproject": json.dumps({
            "FileVersion": 3,
            "EngineAssociation": "",
            "Category": "Rafael",
            "Description": _single_line(description),
            "Modules": [{"Name": "RafaelGame", "Type": "Runtime", "LoadingPhase": "Default"}],
        }, ensure_ascii=False, indent=2),
        "Config/DefaultEngine.ini": "[/Script/EngineSettings.GeneralProjectSettings]\nProjectDisplayedTitle=Rafael Game\nProjectID=00000000-0000-0000-0000-000000000001\n\n[/Script/Engine.Engine]\n+ActiveGameNameRedirects=(OldGameName=\"/Script/TP_Blank\",NewGameName=\"/Script/RafaelGame\")\n",
        "Source/RafaelGame.Target.cs": '''using UnrealBuildTool;\n\npublic class RafaelGameTarget : TargetRules\n{\n    public RafaelGameTarget(TargetInfo Target) : base(Target)\n    {\n        Type = TargetType.Game;\n        DefaultBuildSettings = BuildSettingsVersion.V5;\n        ExtraModuleNames.Add("RafaelGame");\n    }\n}\n''',
        "Source/RafaelGameEditor.Target.cs": '''using UnrealBuildTool;\n\npublic class RafaelGameEditorTarget : TargetRules\n{\n    public RafaelGameEditorTarget(TargetInfo Target) : base(Target)\n    {\n        Type = TargetType.Editor;\n        DefaultBuildSettings = BuildSettingsVersion.V5;\n        ExtraModuleNames.Add("RafaelGame");\n    }\n}\n''',
        "Source/RafaelGame/RafaelGame.Build.cs": '''using UnrealBuildTool;\n\npublic class RafaelGame : ModuleRules\n{\n    public RafaelGame(ReadOnlyTargetRules Target) : base(Target)\n    {\n        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;\n        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "InputCore" });\n    }\n}\n''',
        "Source/RafaelGame/RafaelGame.cpp": '''#include "Modules/ModuleManager.h"\n\nIMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, RafaelGame, "RafaelGame");\n''',
        "Source/RafaelGame/RafaelGameGameMode.h": '''#pragma once\n\n#include "CoreMinimal.h"\n#include "GameFramework/GameModeBase.h"\n#include "RafaelGameGameMode.generated.h"\n\nUCLASS()\nclass RAFAELGAME_API ARafaelGameGameMode : public AGameModeBase\n{\n    GENERATED_BODY()\n};\n''',
        "Source/RafaelGame/RafaelGameGameMode.cpp": '''#include "RafaelGameGameMode.h"\n\n// Regras do modo de jogo devem ser adicionadas em pequenas unidades testáveis.\n''',
        "Content/README.md": "# Conteúdo Unreal\n\nOrganize mapas, personagens, materiais e animações por feature. Não copie assets de terceiros sem licença.\n",
    }


def _godot_files(description: str) -> dict[str, str]:
    return {
        "project.godot": f'''[application]\nconfig/name="Rafael Game"\nconfig/description="{_single_line(description)}"\nrun/main_scene="res://scenes/main.tscn"\n\n[display]\nwindow/size/viewport_width=960\nwindow/size/viewport_height=540\nwindow/size/window_width_override=960\nwindow/size/window_height_override=540\n\n[rendering]\nrenderer/rendering_method="gl_compatibility"\nrenderer/rendering_method.mobile="gl_compatibility"\n\n[physics]\ncommon/enable_pause_aware_picking=true\n''',
        "scenes/main.tscn": '''[gd_scene load_steps=3 format=3]\n\n[ext_resource path="res://scripts/main.gd" type="Script" id="1"]\n[ext_resource path="res://scripts/player.gd" type="Script" id="2"]\n\n[node name="Main" type="Node2D"]\nscript = ExtResource("1")\n\n[node name="Player" type="CharacterBody2D" parent="."]\nposition = Vector2(480, 270)\nscript = ExtResource("2")\n''',
        "scripts/main.gd": '''extends Node2D\n\n## Ponto de entrada mínimo. Mantenha regras de jogo fora da cena quando possível.\nfunc _ready() -> void:\n    _ensure_input_actions()\n\nfunc _ensure_input_actions() -> void:\n    for action in ["move_left", "move_right", "move_up", "move_down"]:\n        if not InputMap.has_action(action):\n            InputMap.add_action(action)\n''',
        "scripts/player.gd": '''class_name RafaelPlayer\nextends CharacterBody2D\n\n@export var speed: float = 220.0\n@export var acceleration: float = 1200.0\n\nfunc _physics_process(delta: float) -> void:\n    var direction := Input.get_vector("move_left", "move_right", "move_up", "move_down")\n    if direction == Vector2.ZERO:\n        direction = Vector2(\n            float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A)),\n            float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W))\n        ).normalized()\n    var target := direction * speed\n    velocity = velocity.move_toward(target, acceleration * delta)\n    move_and_slide()\n''',
    }


def _unity_files(description: str) -> dict[str, str]:
    return {
        "README.md": f"# Rafael Game\n\nProjeto Unity inicial. Objetivo: {description}\n\nAbra pelo Unity Hub e confirme a versão do editor antes de executar.\n",
        "Assets/Scripts/GameBootstrap.cs": '''using UnityEngine;\n\npublic sealed class GameBootstrap : MonoBehaviour\n{\n    private void Awake()\n    {\n        Application.targetFrameRate = 60;\n    }\n}\n''',
        "Assets/Scripts/AnimationStateDriver.cs": '''using UnityEngine;\n\npublic sealed class AnimationStateDriver : MonoBehaviour\n{\n    [SerializeField] private Animator animator;\n\n    private void Update()\n    {\n        if (animator == null) return;\n        Vector3 movement = new Vector3(Input.GetAxisRaw("Horizontal"), 0f, Input.GetAxisRaw("Vertical"));\n        animator.SetFloat("Speed", movement.magnitude);\n    }\n}\n''',
    }


def _blender_files(description: str) -> dict[str, str]:
    return {
        "README.md": f"# Rafael Blender Workspace\n\nObjetivo: {description}\n\nO script abaixo apenas cria uma animação local; revise antes de executar no Blender.\n",
        "scripts/create_animation.py": '''import bpy\n\n# Script deliberadamente pequeno: executa apenas dentro do arquivo aberto no Blender.\nobj = bpy.context.active_object\nif obj is None:\n    raise RuntimeError("Selecione um objeto antes de executar o script.")\nobj.animation_data_clear()\nobj.rotation_mode = "XYZ"\nobj.rotation_euler = (0.0, 0.0, 0.0)\nobj.keyframe_insert(data_path="rotation_euler", frame=1)\nobj.rotation_euler[2] = 3.14159\nobj.keyframe_insert(data_path="rotation_euler", frame=30)\nobj.rotation_euler[2] = 6.28318\nobj.keyframe_insert(data_path="rotation_euler", frame=60)\n''',
    }


def _web_files(engine: str, description: str) -> dict[str, str]:
    dependencies = {"@babylonjs/core": "latest"} if engine == "babylon" else {"phaser": "latest"}
    files = {
        "README.md": f"# Rafael {engine.title()} Game\n\nObjetivo: {description}\n\nUse a ferramenta de desenvolvimento web do projeto para instalar dependências; este scaffold não executa comandos.\n",
        "src/game/GameWorld.ts": '''export class GameWorld {\n  private elapsed = 0;\n\n  update(deltaSeconds: number): void {\n    this.elapsed += Math.max(0, deltaSeconds);\n  }\n\n  getElapsed(): number {\n    return this.elapsed;\n  }\n}\n''',
        "src/game/AnimationState.ts": '''export type AnimationState = "idle" | "walk" | "run" | "action";\n\nexport function chooseAnimation(speed: number, action: boolean): AnimationState {\n  if (action) return "action";\n  if (speed > 0.75) return "run";\n  if (speed > 0.05) return "walk";\n  return "idle";\n}\n''',
        "src/game/LevelGraph.ts": '''export type LevelNode = { id: string; next: string[]; checkpoint?: boolean };\n\nexport function validateLevelGraph(nodes: LevelNode[]): string[] {\n  const ids = new Set(nodes.map((node) => node.id));\n  return nodes.flatMap((node) => node.next.filter((target) => !ids.has(target)).map((target) => `${node.id}->${target}`));\n}\n''',
        "package.json": json.dumps({
            "private": True,
            "type": "module",
            "scripts": {"typecheck": "tsc --noEmit", "build": "vite build"},
            "dependencies": dependencies,
            "devDependencies": {"typescript": "latest", "vite": "latest"},
        }, ensure_ascii=False, indent=2),
        "tsconfig.json": json.dumps({"compilerOptions": {"target": "ES2020", "module": "ESNext", "moduleResolution": "Bundler", "strict": True, "noEmit": True}, "include": ["src"]}, indent=2),
    }
    if engine == "babylon":
        files.update({
            "index.html": "<!doctype html>\n<html lang=\"pt-BR\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Rafael Game</title></head><body><canvas id=\"game\"></canvas><script type=\"module\" src=\"/src/main.ts\"></script></body></html>\n",
            "src/main.ts": '''import { createScene } from "./game/SceneBootstrap";\n\nconst canvas = document.querySelector<HTMLCanvasElement>("#game");\nif (!canvas) throw new Error("Canvas do jogo não encontrado");\nconst { engine, scene } = createScene(canvas);\nengine.runRenderLoop(() => scene.render());\nwindow.addEventListener("resize", () => engine.resize(), { passive: true });\n''',
            "src/game/SceneBootstrap.ts": '''import { Engine, Scene, ArcRotateCamera, HemisphericLight, Vector3 } from "@babylonjs/core";\n\nexport function createScene(canvas: HTMLCanvasElement): { engine: Engine; scene: Scene } {\n  const engine = new Engine(canvas, true, { preserveDrawingBuffer: false, stencil: false });\n  const scene = new Scene(engine);\n  const camera = new ArcRotateCamera("camera", Math.PI / 2, Math.PI / 3, 8, Vector3.Zero(), scene);\n  camera.attachControl(canvas, true);\n  new HemisphericLight("light", new Vector3(0, 1, 0), scene);\n  return { engine, scene };\n}\n''',
            "src/game/AssetBudget.ts": '''export const ASSET_BUDGET = { maxTextureBytes: 8_000_000, maxActiveMeshes: 250, maxParticleSystems: 8 };\n\nexport function withinBudget(activeMeshes: number, textureBytes: number): boolean {\n  return activeMeshes <= ASSET_BUDGET.maxActiveMeshes && textureBytes <= ASSET_BUDGET.maxTextureBytes;\n}\n''',
        })
    elif engine == "phaser":
        files.update({
            "index.html": "<!doctype html>\n<html lang=\"pt-BR\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Rafael Game</title></head><body><div id=\"game\"></div><script type=\"module\" src=\"/src/main.ts\"></script></body></html>\n",
            "src/main.ts": '''import Phaser from "phaser";\nimport { BootScene } from "./scenes/BootScene";\nimport { MainScene } from "./scenes/MainScene";\n\nnew Phaser.Game({\n  type: Phaser.AUTO,\n  parent: "game",\n  width: 960,\n  height: 540,\n  backgroundColor: "#101827",\n  render: { antialias: false, roundPixels: true },\n  scene: [BootScene, MainScene],\n});\n''',
            "src/scenes/BootScene.ts": '''import Phaser from "phaser";\n\nexport class BootScene extends Phaser.Scene {\n  constructor() { super("BootScene"); }\n  create(): void { this.scene.start("MainScene"); }\n}\n''',
            "src/scenes/MainScene.ts": '''import Phaser from "phaser";\n\nexport class MainScene extends Phaser.Scene {\n  private player?: Phaser.GameObjects.Rectangle;\n  private cursors?: Phaser.Types.Input.Keyboard.CursorKeys;\n  constructor() { super("MainScene"); }\n  create(): void {\n    this.player = this.add.rectangle(480, 270, 32, 32, 0x66ccff);\n    this.cursors = this.input.keyboard?.createCursorKeys();\n  }\n  update(_time: number, _delta: number): void {\n    if (!this.player || !this.cursors) return;\n    if (this.cursors.left.isDown) this.player.x -= 2;\n    if (this.cursors.right.isDown) this.player.x += 2;\n    if (this.cursors.up.isDown) this.player.y -= 2;\n    if (this.cursors.down.isDown) this.player.y += 2;\n  }\n}\n''',
        })
    return files


def _animation_files(engine: str) -> dict[str, str]:
    if engine == "godot":
        return {"scripts/animation_controller.gd": '''class_name RafaelAnimationController\nextends Node\n\n@export var animation_player: AnimationPlayer\n\nfunc play_state(state: String) -> void:\n    if animation_player == null:\n        return\n    if animation_player.has_animation(state):\n        animation_player.play(state)\n'''}
    if engine == "unity":
        return {"Assets/Scripts/AnimationStateDriver.cs": '''using UnityEngine;\n\npublic sealed class AnimationStateDriver : MonoBehaviour\n{\n    [SerializeField] private Animator animator;\n    [SerializeField] private float runThreshold = 0.75f;\n\n    private void Update()\n    {\n        if (animator == null) return;\n        float speed = new Vector2(Input.GetAxisRaw("Horizontal"), Input.GetAxisRaw("Vertical")).magnitude;\n        animator.SetFloat("Speed", speed);\n        animator.SetBool("Moving", speed > 0.05f);\n        animator.SetBool("Running", speed > runThreshold);\n    }\n}\n'''}
    if engine == "blender":
        return {"scripts/create_animation.py": _blender_files("")["scripts/create_animation.py"]}
    return {"src/game/AnimationState.ts": '''export type AnimationState = "idle" | "walk" | "run" | "action";\n\nexport function chooseAnimation(speed: number, action: boolean): AnimationState {\n  if (action) return "action";\n  if (speed > 0.75) return "run";\n  if (speed > 0.05) return "walk";\n  return "idle";\n}\n'''}


def _mod_files(engine: str, game_name: str) -> dict[str, str]:
    return {
        "mods/README.md": f"# Template de mod — {game_name or 'jogo'}\n\nEngine/formato: {engine}\n\nDescreva aqui a versão do jogo, a ferramenta oficial usada, a licença dos assets e como reverter o mod.\n\nEste template não contém bypass de DRM, anti-cheat, autenticação ou injeção de input.\n",
        "mods/manifest.json": json.dumps({"name": _slug(game_name or "rafael_mod"), "version": "0.1.0", "files": [], "requires_confirmation": True}, indent=2, ensure_ascii=False),
        "mods/CHANGELOG.md": "# Changelog do mod\n\n## 0.1.0\n\n- Estrutura inicial criada para revisão manual.\n",
    }


def _prototype_files(engine: str, description: str, genre: str, platform: str, art_style: str) -> dict[str, str]:
    """Documenta uma vertical slice pequena sem executar a engine."""
    return {
        "PROTOTYPE_SCOPE.md": f"""# Escopo da vertical slice

**Engine:** {engine}
**Descrição:** {description or 'Defina a fantasia principal.'}
**Gênero:** {genre or 'a definir'}
**Plataforma:** {platform or 'a definir'}
**Direção de arte:** {art_style or 'a definir'}

## Critério de sucesso

O jogador deve conseguir iniciar uma sessão, executar a mecânica principal, receber feedback visual e sonoro mínimo, alcançar um objetivo curto e reiniciar sem perder o controle.

## Limites do protótipo

- Uma cena ou mapa curto.
- Um personagem controlável.
- Um objetivo principal e uma condição de falha.
- Até três tipos de entidade antes de medir desempenho.
- Arte provisória registrada no manifesto, sem assets sem licença.
- Sem multiplayer, loja, monetização ou mundo aberto antes da validação da mecânica.

## Ordem de implementação

1. Entrada e movimento.
2. Colisão e câmera.
3. Mecânica principal.
4. Feedback, HUD e pausa.
5. Reinício e smoke tests.
6. Medição no hardware-alvo.
""",
        "TECHNICAL_DESIGN.md": f"""# Design técnico da vertical slice

**Engine:** {engine}

## Camadas

- **Core:** regras puras, estados e dados serializáveis.
- **Gameplay:** entidades, colisões, objetivos e eventos.
- **Presentation:** sprites, modelos, animações, áudio e UI.
- **Platform:** entrada, janela, armazenamento e integração específica da engine.
- **Tools:** importação, validação e relatórios; não fazem parte do runtime final.

## Contratos mínimos

- Todo evento de gameplay deve ter emissor e consumidor identificáveis.
- Toda transição de animação deve possuir estado inicial, estado final e condição.
- Todo caminho de asset deve existir no manifesto.
- Toda operação de salvamento deve ser testável sem depender da interface.
- O runtime não deve ler segredos, executar subprocessos ou baixar conteúdo.
""",
        "tests/VERTICAL_SLICE_CHECKLIST.md": """# Checklist da vertical slice

- [ ] O projeto abre na engine-alvo sem erro crítico.
- [ ] O jogador consegue iniciar, pausar e reiniciar.
- [ ] O movimento respeita limites e colisões.
- [ ] A mecânica principal tem feedback de estado.
- [ ] A animação muda de forma determinística.
- [ ] O objetivo e a falha podem ser reproduzidos.
- [ ] A memória e a taxa de quadros foram medidas no perfil Lite.
- [ ] Nenhum asset sem licença ou arquivo executável entrou no projeto.
""",
    }


def _quality_files(engine: str, description: str, genre: str, platform: str, art_style: str) -> dict[str, str]:
    """Gera documentação de produção sem depender de ferramentas externas."""
    return {
        "design/PRODUCTION_PIPELINE.md": f"""# Pipeline de produção

**Engine:** {engine}
**Gênero:** {genre or 'a definir'}
**Plataforma:** {platform or 'a definir'}
**Direção de arte:** {art_style or 'a definir'}

## Fases

1. **Descoberta:** definir a fantasia do jogador, o público e o escopo mínimo.
2. **Protótipo:** testar somente a mecânica principal com arte provisória.
3. **Vertical slice:** entregar uma pequena parte com código, arte, áudio, UI e salvamento funcionando juntos.
4. **Produção:** ampliar conteúdo por lotes pequenos, com teste de regressão a cada marco.
5. **Polimento:** corrigir controles, leitura visual, acessibilidade e desempenho antes de adicionar efeitos.
6. **Entrega:** revisar licença, logs, configurações, builds e plano de reversão.

## Definition of Done

- A mecânica principal pode ser repetida sem reiniciar o editor.
- Erros reproduzíveis têm passos, evidência e prioridade registrada.
- Cada asset possui origem, licença, tamanho e destino documentados.
- O modo Lite tem resolução, efeitos e densidade de entidades controláveis.
- Nenhum build, instalação ou script externo é executado sem confirmação.

## Regra de escopo

Não adicionar uma engine, sistema online ou pacote visual pesado ao protótipo antes de validar a cena mínima no hardware-alvo.
""",
        "design/ANIMATION_PLAN.md": """# Plano de animação

## Estados mínimos

`idle -> locomotion -> action -> recovery`; `hit` e `disabled` interrompem a locomoção somente quando a regra do jogo exigir.

## Regras

- Use uma máquina de estados explícita, não dezenas de condicionais espalhadas.
- Defina duração, prioridade, interrupção e retorno para cada estado.
- Separe animação visual da regra de dano, movimento e interação.
- Faça transições com parâmetros mensuráveis, como velocidade, grounded e ação.
- Para 2D, prefira atlas e poucos frames bem escolhidos; para 3D, use rig compartilhado e LOD quando apropriado.
- Teste a animação em velocidade normal, pausa, baixa taxa de quadros e troca de cena.
""",
        "design/BUG_TRIAGE.md": """# Triagem de bugs

| Prioridade | Critério | Ação |
|---|---|---|
| P0 | Corrupção de dados, falha de segurança ou bloqueio total | parar a entrega e preservar logs |
| P1 | Jogo não inicia, progresso é perdido ou mecânica principal quebra | reproduzir antes de adicionar conteúdo |
| P2 | Falha localizada sem bloquear a sessão | corrigir no próximo marco |
| P3 | Polimento, texto ou ajuste visual | registrar para a fase de acabamento |

## Registro mínimo

- versão do projeto e engine;
- passos para reproduzir;
- resultado esperado e observado;
- hardware e configuração Lite/normal;
- arquivo de log sem chaves, tokens ou dados pessoais.
""",
        "tests/SMOKE_TESTS.md": """# Smoke tests

1. Abrir a cena inicial sem mensagens críticas.
2. Iniciar, pausar e reiniciar uma sessão.
3. Mover o personagem e validar colisões.
4. Ativar a mecânica principal e trocar de estado de animação.
5. Entrar e sair de um nível sem perder o estado esperado.
6. Repetir em configuração Lite e registrar FPS, memória e tempo de carregamento.
7. Revisar arquivos alterados antes de qualquer build ou instalação.
""",
        "design/ASSET_MANIFEST.json": json.dumps({
            "schema": 1,
            "engine": engine,
            "assets": [],
            "fields": ["path", "type", "source", "license", "bytes", "target", "optimized"],
            "policy": "Não usar asset sem origem/licença registrada; evitar duplicatas e arquivos maiores que o orçamento do alvo.",
        }, ensure_ascii=False, indent=2),
    }


def _scan_files(root: Path) -> tuple[list[Path], list[str]]:
    ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "Library", "Temp", "builds"}
    files: list[Path] = []
    warnings: list[str] = []
    if not root.exists():
        return files, ["A pasta do projeto não existe."]
    for path in root.rglob("*"):
        # Só as pastas DENTRO do projeto contam: comparar o caminho absoluto ignorava o
        # projeto inteiro quando ele morava sob "Temp", "Library", "builds"... (revisão vazia
        # = falso "nenhum problema").
        if any(part in ignored for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            files.append(path)
            if len(files) >= MAX_SCAN_FILES:
                warnings.append(f"Limite de {MAX_SCAN_FILES} arquivos atingido; a revisão foi truncada.")
                break
    return files, warnings


def _review(root: Path) -> dict:
    files, warnings = _scan_files(root)
    findings: list[dict] = []
    language_counts: dict[str, int] = {}
    for path in files:
        suffix = path.suffix.lower() or "[sem extensão]"
        language_counts[suffix] = language_counts.get(suffix, 0) + 1
        try:
            if path.stat().st_size > MAX_READ_BYTES:
                warnings.append(f"Arquivo grande ignorado: {path.relative_to(root)}")
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for severity, pattern, message in _DANGEROUS_PATTERNS:
            if pattern.search(text):
                findings.append({"severity": severity, "file": str(path.relative_to(root)), "message": message})
        if "TODO" in text or "FIXME" in text:
            findings.append({"severity": "info", "file": str(path.relative_to(root)), "message": "Há marcador TODO/FIXME para revisar."})
    return {"ok": True, "root": str(root), "files_scanned": len(files), "extensions": language_counts, "findings": findings, "warnings": warnings}


def _syntax_check(root: Path) -> dict:
    files, warnings = _scan_files(root)
    errors: list[dict] = []
    checked = 0
    for path in files:
        if path.suffix.lower() != ".py" or path.stat().st_size > MAX_READ_BYTES:
            continue
        checked += 1
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            errors.append({"file": str(path.relative_to(root)), "error": str(exc)})
    return {"ok": not errors, "root": str(root), "python_files_checked": checked, "errors": errors, "warnings": warnings}


def game_development(parameters: dict, player=None) -> dict:
    """Executa uma operação segura de desenvolvimento de jogos."""
    p = parameters or {}
    action = str(p.get("action", "plan")).strip().lower()
    engine = _engine(p.get("engine", "generic"))
    description = str(p.get("description", "")).strip()
    genre = str(p.get("genre", "")).strip()
    platform = str(p.get("platform", "")).strip()
    art_style = str(p.get("art_style", p.get("style", ""))).strip()
    project_name = str(p.get("project_name", "rafael_game")).strip()
    root = _resolve_project(p.get("project_path", ""), project_name)
    overwrite = bool(p.get("overwrite", False))

    if action in {"review", "code_review", "debug"}:
        return _review(root)
    if action in {"check", "test", "validate"}:
        return _syntax_check(root)
    if action == "plan":
        root.mkdir(parents=True, exist_ok=True)
        files = {
            "PLAN.md": _plan_markdown(description, engine, genre, platform, art_style),
            "STRUCTURE.md": _structure_markdown(engine),
        }
    elif action in {"scaffold", "full_scaffold", "complete_scaffold"}:
        root.mkdir(parents=True, exist_ok=True)
        if engine == "godot":
            files = _godot_files(description)
        elif engine == "unity":
            files = _unity_files(description)
        elif engine == "unreal":
            files = _unreal_files(description)
        elif engine == "blender":
            files = _blender_files(description)
        else:
            files = _web_files(engine, description)
        files.update({"PLAN.md": _plan_markdown(description, engine, genre, platform, art_style), "STRUCTURE.md": _structure_markdown(engine)})
        if action in {"full_scaffold", "complete_scaffold"}:
            files.update(_design_files(description, engine, genre, platform, art_style))
            files.update(_character_files(engine))
            files.update(_level_files(engine))
            files.update(_asset_plan_files(engine))
            files.update(_performance_files(engine))
            files.update(_animation_files(engine))
            files.update(_quality_files(engine, description, genre, platform, art_style))
            files.update(_prototype_files(engine, description, genre, platform, art_style))
            files.update(_mod_files(engine, project_name))
    elif action in {"design", "design_docs", "game_design"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _design_files(description, engine, genre, platform, art_style)
    elif action in {"character", "characters", "character_template"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _character_files(engine)
    elif action in {"level", "levels", "map", "map_template"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _level_files(engine)
    elif action in {"assets", "asset_plan", "asset_brief"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _asset_plan_files(engine)
    elif action in {"performance", "optimization", "optimize"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _performance_files(engine)
    elif action in {"animation", "animation_template"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _animation_files(engine)
    elif action in {"mod", "mod_template"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _mod_files(engine, project_name)
    elif action in {"quality", "production", "qa", "pipeline"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _quality_files(engine, description, genre, platform, art_style)
    elif action in {"prototype", "vertical_slice", "slice"}:
        root.mkdir(parents=True, exist_ok=True)
        files = _prototype_files(engine, description, genre, platform, art_style)
    else:
        return {"ok": False, "message": "Ação inválida. Use plan, scaffold, full_scaffold, prototype, design, character, map, assets, performance, animation, mod_template, quality, review, debug ou check."}

    results = []
    for relative, content in files.items():
        results.append(_write_if_missing(root, relative, content, overwrite=overwrite))
    if player:
        player.write_log(f"[Games] {action} concluído em {root}")
    return {"ok": True, "action": action, "engine": engine, "project_path": str(root), "files": results, "message": "Arquivos criados de forma segura; nenhuma execução foi iniciada."}
