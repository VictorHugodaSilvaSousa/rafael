# Rafael v117 — HUD Pixel Art

## Objetivo
Reformular a HUD do Rafael para uma identidade visual própria, mais pixel-art, menos dependente de anéis/efeitos circulares e mais próxima de um painel de controle de ficção científica em blocos.

## Alterações
- HUD principal redesenhada em cartões e painéis pixelados.
- Fundo com grade de pixels e blocos de cor.
- Tipografia monoespaçada e elementos retangulares.
- Retrato do Rafael renderizado com `FastTransformation` para efeito pixelado.
- Painel de navegação por imagem.
- Painel de monitoramento de sistema.
- Painel OCR/contexto.
- Painel de ações e skills.
- Barra inferior de estado da voz.
- Mantida a separação do pipeline de áudio/microfone.
- Mantidos os estados `LISTENING`, `SPEAKING`, `MUTED`, `THINKING` e `PROCESSING`.
- Mantidos modos Lite/Ultra Lite e os mecanismos existentes de limitação de animação.
- Sem dependência de uma imagem de referência externa: todos os elementos da HUD são desenhados pelo próprio Qt.

## Validação
- `python -m py_compile ui.py`: OK
- `python -m compileall -q`: OK
- Suíte completa `pytest`: não executada até o fim neste ambiente porque `PyQt6` não está instalado.
