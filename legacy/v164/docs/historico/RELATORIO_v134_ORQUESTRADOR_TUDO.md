# Rafael v134 — Orquestrador Modular

Adicionada uma camada única de orquestração para compor capacidades sem manter trabalhadores permanentes.

## Capacidades
- contexto, planejamento, roteamento e estado de tarefas
- voz e recuperação (coordenação; PCM permanece inalterado)
- arquivos, comparação, planilhas e auditoria acadêmica
- indexação, diagnóstico, refatoração, testes e dependências
- automação Windows, localização visual e verificação de ações
- pesquisa, fontes e navegação
- relatórios, dashboards, Power BI e SQL
- fila de tarefas, política de recursos, rollback, permissões e auditoria
- modo seguro e recuperação

## Segurança
Shell arbitrário não é executado pelo orquestrador. Testes permitidos são limitados a compileall/pytest. Git commit e rollback exigem confirmação explícita.

## Desempenho
A nova camada é lazy e só carrega quando `agent_orchestrator` é acionado. Não cria worker permanente de IA, voz ou visão.
