# Rafael v118 — HUD Pixel Art Refinada

## Objetivo
Refinar a HUD da v117 para ficar visualmente mais elegante e próxima da referência fornecida pelo usuário, sem copiar a composição de terceiros.

## Alterações
- novo trilho superior com navegação visual por módulos;
- identidade/avatar em card maior com pixelização nearest-neighbour;
- cards de status AI Core / Sync / Privacy;
- Quick Skills com hierarquia visual melhor;
- painel central de Navegação por Imagem com preview, alvo, similaridade e ações;
- painel de OCR/contexto e painel de ações rápidas;
- coluna direita com Chat/Activity e Monitor/System;
- dock inferior dedicado à voz com estado, waveform e comando de rearmar voz;
- grid e bordas pixel-art mais discretos;
- paleta original baseada em ciano, violeta, âmbar, rosa e verde;
- redução de trabalho contínuo: rings e partículas antigos deixaram de ser atualizados porque não são desenhados nesta HUD.

## Compatibilidade
A alteração foi limitada ao `HudCanvas` e não altera o pipeline de microfone/áudio, processamento de arquivos, skills ou automações.

## Validação
- `python -m py_compile rafael_v106/ui.py`: OK
- `python -m compileall -q rafael_v106`: OK
- teste visual completo via Qt não executado neste ambiente por ausência de PyQt6.
