# Rafael — Studio de Jogos Visual v89

## O que foi corrigido

Antes, o modo local de mídia criava um card de conceito com o prompt escrito. Ele era uma prévia informativa, mas não era um personagem, cenário ou efeito importável. A partir desta versão, a criação local produz assets 2D reais, leves e sem texto no desenho.

| Pedido | Arquivo criado | Uso prático |
|---|---|---|
| Personagem, herói, inimigo, NPC ou animação | Folha de sprites PNG transparente 4 × 4 | Estados `idle`, `walk`, `action` e `recover` |
| Cenário, mapa, arena, cidade, floresta ou labirinto | Fundo PNG em camadas | Protótipo e composição de nível |
| Partícula, magia, fogo, explosão ou VFX | Atlas PNG transparente 4 × 4 | Efeito em loop, recomendado a 18 FPS |
| Capa ou key art | Cena ilustrada com personagem | Apresentação do projeto |

Os assets são **determinísticos e locais**. Isso mantém o perfil Lite leve, não usa GPU para IA, não baixa modelos e não envia prompts. Eles são uma base importável para o primeiro protótipo; arte final de alta fidelidade continua exigindo um provedor visual explicitamente configurado e autorizado.

## Como pedir ao Rafael

Peça uma criação completa e confirme quando ele mostrar a prévia. Exemplos:

```text
Rafael, crie os assets do meu jogo Kael: um personagem principal, uma floresta de batalha e partículas de magia azul.
Rafael, gere um personagem guerreiro para o jogo e inclua animações de parado, andar e ataque.
Rafael, crie o cenário de uma arena vulcânica e partículas de fogo leves.
```

Os arquivos ficam em `assets/generated/` dentro da pasta do projeto de jogo. O arquivo `game_assets.json` descreve tamanhos, frames e estados de cada sprite; `media_manifest.json` registra todos os arquivos criados.

## Importação e desempenho

No Godot, importe o PNG do personagem como `SpriteFrames`, usando 4 colunas e 4 linhas. No Phaser ou Babylon.js, carregue-o como spritesheet com `frameWidth` e `frameHeight` indicados no `game_assets.json`. Para partículas, use o atlas em modo aditivo e limite a 48 instâncias simultâneas no perfil Lite.

> O Rafael não executa engines, instala pacotes nem sobrescreve assets durante essa criação. A gravação exige confirmação explícita.

## Validação visual

Foram verificadas uma folha de sprites e um atlas de partículas produzidos pelo modo local. Ambos usam PNG RGBA sem o card de texto antigo. A folha apresenta 16 quadros com silhueta de personagem e os quatro estados de animação; o atlas apresenta 16 quadros progressivos próprios para loop de efeito. A transparência pode aparecer preta em alguns visualizadores, mas é preservada no arquivo para importação na engine.
