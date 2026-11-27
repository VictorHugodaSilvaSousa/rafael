# Rafael v155 — Adaptive Governance

A v155 consolida quatro capacidades de confiabilidade:

1. **Reward Loop**: decisões são registradas localmente; ausência de correção por 30s rende +1 e feedback negativo/interrupção aplica -1. O estado fica em `memory/rafael_engine_v2/9c2cf436ff3d.json`.
2. **Latency Guard**: rotas acima de 1,5s acumulam penalidades em `route_penalties.json`; após repetição a política sinaliza fallback local.
3. **Hardware Guardian**: monitora temperatura, CPU e RAM e pode ativar `background_low_power_mode`, pausar `background_cron_engine` de forma reversível e manter o áudio/microfone intactos.
4. **DAG + Site Integrity**: tarefas têm níveis topológicos e rejeitam ciclos; o monitor IFB verifica TLS e alterações abruptas em scripts.

O modo de segurança é conservador: nenhum código arbitrário é executado pelas skills e o áudio/microfone não são alterados pelo governor.
