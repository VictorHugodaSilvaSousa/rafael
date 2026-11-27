# Rafael v138 — Aprendizado por Reforço Local

Implementada uma camada de aprendizado por reforço leve inspirada no conceito enviado. O sistema não treina um modelo generativo; ele aprende preferências entre estratégias locais usando feedback de recompensa.

## Capacidades
- reinforcement_feedback: registra recompensa em [-1, 1].
- reinforcement_select: escolhe a melhor estratégia entre candidatas usando valor aprendido e exploração limitada.
- reinforcement_status: mostra estatísticas.
- reinforcement_reset: apaga a política com confirmação.

A política fica em `memory/learning/policy.json`, sem workers contínuos e com escrita atômica.
