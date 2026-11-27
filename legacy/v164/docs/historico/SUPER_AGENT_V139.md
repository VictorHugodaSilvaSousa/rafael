# Rafael v139 — Super Agent

Nova camada de orquestração para tarefas compostas.

## Fluxo

`pedido -> plano -> dependências -> execução paralela controlada -> validação -> auditoria`

## Ações

- `capabilities`
- `plan`
- `execute`
- `status`
- `health`
- `recover`
- `remember`
- `recall`
- `resource_policy`

A execução paralela é limitada às etapas de análise/consulta. O módulo não aceita shell arbitrário.
