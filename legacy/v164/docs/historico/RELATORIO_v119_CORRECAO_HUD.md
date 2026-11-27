# Rafael v119 — Correção de crash da HUD

## Problema
A HUD v118 calculava algumas alturas como `outer_h * 0.54` e `outer_h * 0.44`, produzindo `float`. O `QPainter.fillRect()` usado nessa camada aceita uma sobrecarga inteira e encerrava o processo durante `paintEvent`.

## Correção
- `_panel()` agora normaliza `x, y, w, h` com `int()` antes de chamar `QPainter`.
- Foram normalizadas também geometrias diretas do painel de chat e do dock de voz.
- A correção evita que futuros cálculos responsivos em ponto flutuante causem o mesmo crash.

## Validação
- `py_compile`: OK
- `compileall`: OK
