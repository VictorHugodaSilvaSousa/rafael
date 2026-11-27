# Rafael v90 — Produção Integrada de Jogos

Esta versão adiciona ao Rafael um fluxo único para criar um lote local de conteúdo de jogo. Ele coordena **personagem, NPC, arma, item, cenário, partículas e capa**, gera arquivos PNG importáveis e prepara os registros necessários para a engine escolhida. O objetivo é evitar que um pedido de criação termine apenas em uma descrição ou em um card textual.

> O Rafael cria assets leves de protótipo e arquivos de integração. Ele não se apresenta como um gerador de arte final por IA, não baixa modelos, não instala engines, não executa builds e não substitui arquivos sem confirmação.

| Recurso | Arquivo gerado | Uso recomendado |
|---|---|---|
| Personagem e NPC | Folha de sprites PNG transparente 4 × 4 | `idle`, `walk`, `action` e `recover` |
| Arma e item | Atlas PNG transparente 4 × 4 | Inventário, coleta, HUD ou sprite de mundo |
| Cenário | Fundo PNG em camadas e mapa lógico | Base visual e organização de nível |
| Partículas | Atlas PNG transparente 4 × 4 | Loop recomendado a 18 FPS e até 48 instâncias no perfil Lite |
| Capa | Ilustração local de cena | Referência visual do projeto |
| Programação | Registro por engine + manifesto JSON | Importação manual e ligação aos controladores do projeto |

## Fluxo recomendado

Primeiro, peça uma prévia. Ela mostra a lista de assets e os caminhos previstos, mas não grava nada.

```text
Rafael, faça uma prévia de produção para o jogo Kael Project no Godot.
```

Depois de conferir o plano, autorize explicitamente a criação.

```text
Rafael, crie o lote de produção do Kael Project no Godot: personagem Kael, NPC guia, espada de cristal, poção azul, floresta, partículas de magia e capa. Pode salvar os arquivos.
```

Para gerar somente uma parte do jogo, descreva os tipos desejados.

```text
Rafael, crie para meu jogo apenas personagem, arma e partículas de fogo, usando o perfil Lite.
Rafael, crie um cenário de labirinto, capa e NPCs para um jogo de aventura no Phaser.
Rafael, valide os assets gerados do Kael Project.
```

Os arquivos são criados dentro de `assets/generated/`. O Rafael também cria `game_production_manifest.json`, que lista cada asset e seus metadados, e um registro simples para a engine selecionada.

| Engine | Registro preparado |
|---|---|
| Godot | `scripts/generated_content_registry.gd` |
| Unity | `Assets/Scripts/RafaelGeneratedContentRegistry.cs` |
| Unreal | `Content/RafaelGenerated/README.md` |
| Phaser ou Babylon.js | `src/game/GeneratedContentRegistry.ts` |
| Blender | `scripts/generated_content_manifest.json` |

## Limites e segurança

O comando `preview` não altera arquivos. O comando `create` só grava com confirmação explícita. Se um arquivo já existir, o Rafael o preserva; a substituição exige também `overwrite=true` e confirmação explícita.

O lote não cria automaticamente uma cena pronta, importa arquivos na engine, instala software ou executa código gerado. Esses passos continuam sob revisão do usuário. Esta decisão preserva o PC do usuário, reduz riscos e mantém o perfil Lite viável em máquinas mais fracas.

## Organização sugerida

Depois da criação, use os arquivos gerados como ponto de partida e conecte-os ao projeto em etapas:

1. Importe os PNGs na engine.
2. Configure os sprites do personagem e do NPC com os quatro estados indicados no manifesto.
3. Conecte o atlas de partículas a um emissor usando o limite do perfil Lite.
4. Use o registro de conteúdo como lista de caminhos, sem executar arquivos externos.
5. Peça ao Rafael uma revisão do protótipo antes de substituir assets já existentes.
