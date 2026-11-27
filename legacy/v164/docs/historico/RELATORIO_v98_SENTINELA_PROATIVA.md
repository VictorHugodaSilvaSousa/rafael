# Rafael v98 — Sentinela Proativa e Plugin Loader

## Implementado

- `actions/plugin_loader.py`: carregador proativo leve e opt-in.
- Usa `schedule` para agendamento de verificações.
- Monitora CPU, memória e disco com limiar + sequência mínima para reduzir falsos alertas.
- No Windows, usa `pywin32`/Event Viewer quando disponível para eventos 4625, 4648, 1102, 7045, 41, 6008, 7031 e 7034.
- Eventos reais acordam o runtime existente por `actions.skill_registry.dispatch_event`, sem criar um núcleo de IA paralelo.
- Adicionado comando `plugin_loader` com `status`, `start` e `stop`. `start` exige confirmação explícita.
- Adicionadas skills `simultaneous_av_recorder`, `cloud_integration_trigger` e `proactive_system_sentinel`.
- O sistema de skills continua sem executar código arbitrário gerado pela IA.
- Áudio e microfone não foram alterados.

## Desempenho

O worker dorme em ciclos de 1 segundo, mas o trabalho pesado só é executado nos horários agendados. A coleta de recursos usa APIs locais do `psutil`; o Event Viewer só é consultado no Windows quando `pywin32` está instalado.

## Segurança

O monitor é defensivo. Ele alerta e dispara skills allowlisted; não mata processos, não altera firewall, não instala persistência e não modifica credenciais automaticamente.

## Testes

20 testes direcionados passaram, incluindo o carregador proativo, skills, alertas de recursos, segurança e processamento múltiplo de arquivos.
