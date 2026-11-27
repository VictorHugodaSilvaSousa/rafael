# Rafael v130 — Capacidades solicitadas

Base: v129_VOZ_LIVE_RECONEXAO_CORRIGIDA.

As oito capacidades solicitadas já possuíam estrutura no projeto; nesta revisão elas foram auditadas e mantidas integradas ao registro declarativo de skills, ao runtime de handlers e ao dispatcher de operações avançadas.

## Skills

- `peripheral_health_ping`: consulta portas seriais e câmeras sem executar ações físicas.
- `web_bridge_navigator`: reutiliza o controlador de navegador existente.
- `background_cron_engine`: usa agendamento local leve/persistente.
- `swarm_specialist_orchestrator`: divide tarefas em especialistas declarativos, sem multiplicar processos de IA.
- `semantic_memory_vault`: consulta o cofre de memória local.
- `offline_agent_core`: consulta a disponibilidade do backend local.
- `autonomous_script_executor`: agenda apenas scripts locais permitidos, com confirmação e raízes autorizadas.
- `thermal_governor_active`: usa o evento `resourceAnomaly` para avaliar temperatura e sinalizar pausa de tarefas opcionais.

## Validação

- Todas as oito skills possuem JSON em `memory/skills/`.
- Todas estão habilitadas e têm handler registrado.
- `peripheral_health_ping` funciona sem hardware opcional quando solicitado com listas vazias.
- `offline_agent_core` permanece somente consultivo e não modifica áudio/microfone.
- `python -m compileall -q .`: OK.
- Testes direcionados v130: 4/4 OK.

Nenhuma alteração foi feita no pipeline de áudio/microfone.
