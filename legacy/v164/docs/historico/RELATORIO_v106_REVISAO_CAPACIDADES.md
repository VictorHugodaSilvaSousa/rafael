# Rafael v106 — revisão integral + hardware + automação avançada

## O que foi revisado

- Compilação de todos os módulos Python com `compileall`.
- Caminhos de execução das skills e do `plugin_loader`.
- Catálogo de ferramentas Live e despacho de ferramentas no `main.py`.
- Proteção contra execução arbitrária em skills: continuam declarativas e usam apenas handlers allowlisted.
- Separação de workers: o agendador avançado usa no máximo um worker compartilhado e não cria um worker por tarefa.
- Correção no `plugin_loader`: `RecordNumber` do Event Viewer passa a ser controlado por log (`Security` e `System`), evitando que um registro de um log bloqueie o outro.
- Eventos críticos do `System` também emitem `systemHealth`, permitindo que o diagnóstico de falhas de processos seja ativado.

## Novas capacidades

### Hardware
- `arduino_serial_gateway`: listar portas, conectar/desconectar, ler e escrever via USB serial.
- `iot_physical_trigger`: enviar comando/pulso serial para relé, luz ou motor, sempre com `confirmed=true`.
- `peripheral_health_ping`: verificar portas seriais e câmeras.

### Automação e navegador
- `web_bridge_navigator`: reutiliza o controlador de navegador já existente.
- `background_cron_engine`: agendamento diário, horário e por intervalo, persistido localmente em `memory/scheduled_jobs.json`.
- `autonomous_script_executor`: agenda apenas scripts `.py`, `.bat` e `.ps1` dentro das raízes locais permitidas e com confirmação.
- `swarm_specialist_orchestrator`: divide uma tarefa em especialistas declarativos sem multiplicar processos de IA desnecessariamente.

### Memória/offline
- `semantic_memory_vault`: consulta o cofre de conhecimento local.
- `offline_agent_core`: informa a disponibilidade do backend local; áudio e microfone permanecem inalterados.

### Segurança e saúde do sistema
- `dependency_shield_scanner`: auditoria de `pip-audit`/`npm audit` quando disponível; nunca instala ferramentas automaticamente.
- `thermal_governor_active`: observa temperatura quando o sistema expõe telemetria.
- `waitable_timer_wakeup`: usa API Win32 para agendamento de wake event, sem prometer que firmware/estado de suspensão aceitará o despertar.
- `unauthorized_login_sentinel`: classifica falhas de login e prepara alerta; bloqueio de rede e câmera continuam separados e exigem confirmação.
- `process_failure_agent`: gera diagnóstico/prompt de correção sem reinício automático.
- `bluetooth_proximity_lock`: consulta proximidade com a infraestrutura existente e exige confirmação antes de bloquear.
- `wifi_adapter_sensing`: monitora conexão e, quando possível, acessibilidade do gateway local; não interpreta RSSI como presença humana.
- `gui_context_extractor`: OCR local opcional a partir de captura fornecida.
- `local_email_digest`: reutiliza o digest IMAP somente leitura já existente.

## Dependências

`pyserial` foi adicionado a `requirements.txt` e `requirements-lite.txt`. O recurso continua opcional em runtime: sem `pyserial`, Rafael informa que a ponte serial não está disponível em vez de falhar na inicialização.

## Testes

- `python -m compileall -q .`: **OK**
- Testes direcionados de v106 + auditoria de alunos + áudio Android: **12/12 OK**
- Plugin loader + templates de skills + timers + imports opcionais: **16/16 OK**
- A suíte completa continua condicionada à instalação do `PyQt6` no ambiente de teste; os testes que importam `main.py` param nesse ponto quando a biblioteca gráfica não está instalada.

## Áudio e microfone

O novo código não modifica o pipeline de áudio/microfone do Rafael. As novas funções de hardware, automação e monitoramento são carregadas sob demanda.
