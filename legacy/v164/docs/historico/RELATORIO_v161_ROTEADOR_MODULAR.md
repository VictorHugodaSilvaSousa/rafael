# Rafael v161 — Roteador Modular e Performance

## Objetivo
Separar o grande dispatcher de ferramentas do `main.py`, deixando o núcleo de UI/Live menor e mais fácil de manter, sem remover capacidades.

## Alterações
- Extraído `_execute_tool_impl` para `core/tool_router.py`.
- `main.py` passa a delegar a execução para o roteador sob demanda.
- O roteador só é configurado na primeira execução de ferramenta; não importa módulos opcionais no startup.
- Mantida a lógica existente de confirmação, execução assíncrona, tratamento de erros, estados da UI e respostas Gemini.
- Corrigida compatibilidade do catálogo lazy: referências de domínio continuam sem import no startup, mas código legado pode acessar `DOMAIN_MODULES[dom].TOOL_DECLARATIONS` sem quebrar o contrato.
- Mantido o catálogo rápido de 16 ferramentas para voz.
- Mantido o monitor NEAD isolado do transporte de voz.

## Resultado estrutural
- `main.py`: 3732 → 2678 linhas.
- O dispatcher de 1060 linhas saiu do núcleo principal.
- O comportamento das ferramentas não foi reescrito; foi apenas deslocado para reduzir acoplamento do arquivo principal.

## Testes
- Testes direcionados: **43 passaram, 2 ignorados**.
- `compileall`: passou.
- Suíte completa: não pôde coletar 5 testes que importam `main/ui` porque este ambiente não possui PyQt6. Isso é uma limitação do ambiente, não uma falha do roteador.

## Observação
A v161 prioriza segurança de regressão: não remove ferramentas e não altera o caminho PCM/voz. O próximo passo, se desejado, é substituir gradualmente os adapters legados por handlers declarativos em `actions/`, reduzindo também imports e ramificações sem fazer uma migração arriscada de uma vez.
