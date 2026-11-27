"""Sistema, segurança, energia, rede e automações locais.

Subconjunto de TOOL_DECLARATIONS do domínio "system_and_security".
Gerado a partir de core/tool_catalog.py (v106) para permitir carregamento
por domínio e reduzir o catálogo monolítico enviado a cada sessão Gemini Live.
Não editar nomes de ferramentas aqui sem atualizar os dispatchers em main.py.
"""

TOOL_DECLARATIONS = [
    {'name': 'capability_evolution',
     'description': 'Laboratório local de evolução supervisionada. Registra propostas e prepara rascunhos sem '
                    'criar ou executar código. Cada rascunho, aprovação, rejeição ou descarte exige confirmação '
                    'explícita. Não instala dependências, não acessa rede e não altera o núcleo ou plugins '
                    'automaticamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'list | status | propose | draft | approve | reject '
                                                             '| discard'},
                                   'title': {'type': 'STRING',
                                             'description': 'Nome curto da habilidade proposta'},
                                   'goal': {'type': 'STRING',
                                            'description': 'Objetivo da habilidade em linguagem natural'},
                                   'proposal_id': {'type': 'STRING',
                                                   'description': 'Identificador da proposta local'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para preparar rascunho ou decidir '
                                                                'proposta'}},
                    'required': []}},

    {'name': 'plugin_loader',
     'description': 'Carregador proativo leve. Depois de ativado com confirmação, usa schedule para checar CPU, '
                    'memória e disco em intervalos limitados e, no Windows, pywin32 para observar eventos '
                    'críticos do Event Viewer. Ao detectar um evento real, acorda o runtime de skills existente '
                    'via dispatch_event. Não cria workers de IA/áudio e não executa código arbitrário.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | start | stop'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Intervalo entre 5 e 300 segundos; padrão '
                                                                       '30'},
                                   'thresholds': {'type': 'OBJECT',
                                                  'description': 'Limiares opcionais: cpu, memory, disk, '
                                                                 'resource_streak, security_cooldown'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para iniciar o monitor proativo'}},
                    'required': ['action']}},

    {'name': 'advanced_operations',
     'description': 'Hub leve para automação avançada do Rafael. Agrupa ponte serial Arduino/ESP, acionamento de '
                    'I/O físico, saúde de periféricos, navegação web existente, agendador local, orquestração de '
                    'especialistas, memória semântica, modo offline, auditoria de dependências, telemetria '
                    'térmica, waitable timer Win32, sentinela de logins, diagnóstico de falhas, proximidade '
                    'Bluetooth, saúde Wi-Fi, OCR de janela e resumo de e-mails. Ações físicas, agendamentos, '
                    'auditorias e bloqueios exigem confirmed=true quando indicado. Não executa comandos shell '
                    'arbitrários.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'serial | iot_trigger | peripheral_health | '
                                                             'web_navigator | schedule | swarm | memory | '
                                                             'offline | dependency_shield | thermal | '
                                                             'waitable_timer | login_sentinel | process_failure '
                                                             '| bluetooth_proximity | wifi_health | gui_ocr | '
                                                             'email_digest'},
                                   'port': {'type': 'STRING', 'description': 'Porta serial, ex. COM4'},
                                   'baudrate': {'type': 'INTEGER', 'description': 'Baud rate, ex. 9600'},
                                   'data': {'type': 'STRING',
                                            'description': 'Dados para enviar ao dispositivo serial'},
                                   'browser_action': {'type': 'STRING',
                                                      'description': 'Para web_navigator: go_to | search | '
                                                                     'new_tab | click | type | fill_form | '
                                                                     'smart_click | smart_type | get_text | '
                                                                     'screenshot | back | forward | reload'},
                                   'browser': {'type': 'STRING',
                                               'description': 'chrome | edge | firefox | brave | vivaldi | '
                                                              'opera'},
                                   'url': {'type': 'STRING', 'description': 'URL HTTPS para navegação'},
                                   'selector': {'type': 'STRING',
                                                'description': 'Seletor do navegador para click/type'},
                                   'text': {'type': 'STRING',
                                            'description': 'Texto da busca, digitação ou extração'},
                                   'query': {'type': 'STRING',
                                             'description': 'Consulta de pesquisa web ou memória'},
                                   'command': {'type': 'STRING',
                                               'description': 'Comando/pulso fornecido pelo usuário para o '
                                                              'dispositivo físico'},
                                   'timeout': {'type': 'NUMBER',
                                               'description': 'Timeout de leitura serial em segundos'},
                                   'ports': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Portas seriais a verificar'},
                                   'camera_indices': {'type': 'ARRAY',
                                                      'items': {'type': 'INTEGER'},
                                                      'description': 'Índices de câmeras a verificar'},
                                   'script': {'type': 'STRING',
                                              'description': 'Script local permitido dentro do projeto ou '
                                                             'memory/scheduled_scripts'},
                                   'kind': {'type': 'STRING', 'description': 'daily | hourly | every_minutes'},
                                   'time': {'type': 'STRING', 'description': 'Horário HH:MM para job diário'},
                                   'minutes': {'type': 'INTEGER',
                                               'description': 'Intervalo em minutos para every_minutes'},
                                   'job_id': {'type': 'STRING',
                                              'description': 'Identificador opcional do agendamento'},
                                   'task': {'type': 'STRING',
                                            'description': 'Tarefa para planejamento de especialistas'},
                                   'specialists': {'type': 'ARRAY',
                                                   'items': {'type': 'STRING'},
                                                   'description': 'Especialistas sugeridos para a tarefa'},
                                   'path': {'type': 'STRING',
                                            'description': 'Caminho de arquivo, pasta ou captura local'},
                                   'limit': {'type': 'INTEGER', 'description': 'Limite de resultados'},
                                   'project_dir': {'type': 'STRING',
                                                   'description': 'Diretório do projeto para auditoria de '
                                                                  'dependências'},
                                   'manager': {'type': 'STRING', 'description': 'pip ou npm'},
                                   'threshold_c': {'type': 'NUMBER',
                                                   'description': 'Limite térmico em graus Celsius'},
                                   'when_epoch': {'type': 'NUMBER',
                                                  'description': 'Unix epoch para o timer Win32'},
                                   'event_id': {'type': 'INTEGER', 'description': 'ID do evento do Windows'},
                                   'failures': {'type': 'INTEGER', 'description': 'Número de falhas observadas'},
                                   'process_name': {'type': 'STRING',
                                                    'description': 'Nome do processo que falhou'},
                                   'error': {'type': 'STRING', 'description': 'Mensagem de erro do processo'},
                                   'address': {'type': 'STRING',
                                               'description': 'Endereço Bluetooth AA:BB:CC:DD:EE:FF'},
                                   'max_items': {'type': 'INTEGER',
                                                 'description': 'Máximo de e-mails não lidos a consultar'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita para ações que alteram '
                                                                'conexões, dispositivos, agendamentos ou '
                                                                'configurações'}},
                    'required': ['action']}},

    {'name': 'plugin_manager',
     'description': 'Lista plugins locais declarativos, informa plugins quebrados sem interromper Rafael e '
                    'altera o estado persistente somente com confirmação. Não carrega, executa nem envia código '
                    'de plugin ao Gemini Live automaticamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'list | status | enable | disable'},
                                   'plugin_id': {'type': 'STRING',
                                                 'description': 'Identificador do plugin local'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para ativar ou desativar'}},
                    'required': []}},

    {'name': 'home_assistant',
     'description': 'Controls the optional local Home Assistant MQTT bridge. Use status first; start requires '
                    'explicit confirmation. It accepts only safe presence, call, volume and media events. It '
                    'never unlocks Windows, changes passwords, or executes arbitrary commands.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | start | stop'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation before start'}},
                    'required': ['action']}},

    {'name': 'home_assistant_http',
     'description': 'Controls only allowlisted lights, switches, input booleans and media players through a '
                    'private local Home Assistant HTTP URL. Requires explicit confirmation and a local token.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'domain': {'type': 'STRING',
                                              'description': 'light | switch | input_boolean | media_player | '
                                                             'homeassistant'},
                                   'service': {'type': 'STRING',
                                               'description': 'turn_on | turn_off | toggle | volume_set'},
                                   'entity_id': {'type': 'STRING',
                                                 'description': 'Exact Home Assistant entity id'},
                                   'value': {'type': 'NUMBER',
                                             'description': 'Volume between 0 and 1 for volume_set'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation before changing a '
                                                                'device'}},
                    'required': ['domain', 'service', 'confirmed']}},

    {'name': 'secure_leave',
     'description': 'Turns off displays when supported and locks the current OS session. It never bypasses or '
                    'changes the Windows password. Requires explicit confirmation.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'confirmed': {'type': 'BOOLEAN', 'description': 'Explicit confirmation'}},
                    'required': ['confirmed']}},

    {'name': 'security_sentinel',
     'description': 'Opt-in defensive local security tools. Webcam motion alerts run only for a confirmed 1–60 '
                    'minute duration; Bluetooth proximity is Linux/bluetoothctl-only and reports connection '
                    'state, not RSSI or distance. Never unlocks Windows or treats face recognition as '
                    'authentication.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'webcam_status | webcam_start | webcam_stop | '
                                                             'webcam_snapshot | login_alert | proximity_status | '
                                                             'auto_lock_check | auto_lock_status | '
                                                             'auto_lock_start | auto_lock_stop | face_presence | '
                                                             'presence_status | presence_start | presence_stop'},
                                   'address': {'type': 'STRING',
                                               'description': 'Bluetooth address AA:BB:CC:DD:EE:FF; optional '
                                                              'when configured locally'},
                                   'camera_index': {'type': 'INTEGER', 'description': 'Camera index, normally 0'},
                                   'duration_minutes': {'type': 'INTEGER',
                                                        'description': 'Webcam sentinel duration from 1 to 60 '
                                                                       'minutes; default 10'},
                                   'send_telegram': {'type': 'BOOLEAN',
                                                     'description': 'Send motion snapshot only when Telegram is '
                                                                    'explicitly configured'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation before camera, login '
                                                                'alerts, proximity lock or snapshots'}},
                    'required': ['action']}},

    {'name': 'local_sentinel',
     'description': 'Opt-in local sentinel for low-rate defensive alerts about network changes, local listening '
                    'ports, new processes, compatible temperature readings, sensitive clipboard changes, '
                    'USB/display events, audio device changes and an advisory watchdog. It starts disabled. '
                    'Firewall rules, process suspension or termination, clipboard clearing, energy-plan changes '
                    'and Windows startup installation always require explicit confirmation.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | start | stop | enable_monitors | '
                                                             'disable_monitors | set_interval | alerts | '
                                                             'clear_clipboard | startup_status | startup_install '
                                                             '| startup_remove | process_inspect | '
                                                             'process_suspend | process_terminate | '
                                                             'firewall_status | block_ip | unblock_ip | '
                                                             'thermal_status | thermal_power_saver | '
                                                             'thermal_balanced | audio_diagnostics'},
                                   'monitors': {'type': 'ARRAY',
                                                'items': {'type': 'STRING'},
                                                'description': 'Subset of network, ports, processes, thermal, '
                                                               'clipboard, usb, display, audio_jack, microphone, '
                                                               'watchdog'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Polling interval from 10 to 300 seconds; '
                                                                       'default 15'},
                                   'pid': {'type': 'INTEGER',
                                           'description': 'Process id for inspect, suspend or terminate'},
                                   'ip': {'type': 'STRING',
                                          'description': 'One IPv4 or IPv6 address for a Windows Firewall rule'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation before persisting monitor '
                                                                'state or changing Windows, network, process, '
                                                                'clipboard or energy settings'}},
                    'required': ['action']}},

    {'name': 'local_operations_center',
     'description': 'Runs explicit, local and bounded checks for PC performance, network status, Sentinel '
                    'alerts, focus state or OCR of a user-selected image. It never starts a monitor, captures '
                    'keyboard/webcam/screen/audio, changes Windows settings or sends data. Focus start and stop '
                    'require confirmed=true.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'overview | performance | network | alerts | focus '
                                                             '| ocr | privacy'},
                                   'samples': {'type': 'INTEGER',
                                               'description': 'One to five bounded performance samples; default '
                                                              'one'},
                                   'focus_action': {'type': 'STRING',
                                                    'description': 'For focus: status | start | poll | stop'},
                                   'file_path': {'type': 'STRING',
                                                 'description': 'Existing user-selected image path for OCR only'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Required for focus start or stop'}},
                    'required': ['action']}},

    {'name': 'idle_automations',
     'description': 'Opt-in, low-rate local automations that operate only while the Local Sentinel is active and '
                    'the PC is idle. They create duplicate-file and cache previews, a local daily activity '
                    'report, a minimal screen-protector payload, and advisory resource/security alerts. They '
                    'never delete files, clear caches, terminate processes, read real emails, create email '
                    'drafts, or send data without a separate explicit confirmation and configured integration.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | start | stop | configure | duplicates | '
                                                             'report | screen | caches_preview | caches_purge | '
                                                             'resources | email_subjects'},
                                   'roots': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Existing local project or document folders for '
                                                            'duplicate audit; never scans entire disks by '
                                                            'default'},
                                   'subjects': {'type': 'ARRAY',
                                                'items': {'type': 'STRING'},
                                                'description': 'Email subjects supplied by the user or another '
                                                               'explicitly configured read-only integration'},
                                   'idle_threshold_seconds': {'type': 'INTEGER',
                                                              'description': 'Idle threshold from 60 to 14400 '
                                                                             'seconds; default 900'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation before enabling '
                                                                'persistent automation, changing its '
                                                                'configuration, or purging caches'}},
                    'required': ['action']}},

    {'name': 'identity_settings',
     'description': "Changes the assistant or user's display name and persists it locally. Use only after the "
                    'user explicitly confirms the requested new name. This never changes Windows account names '
                    'or passwords.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'target': {'type': 'STRING', 'description': 'assistant or user'},
                                   'name': {'type': 'STRING', 'description': 'New display name'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation from the user'}},
                    'required': ['target', 'name', 'confirmed']}},

    {'name': 'wifi_sensing',
     'description': 'Checks the real Wi-Fi sensing capability. Always call status first. If supported=false or '
                    'can_enable=false, report that the adapter/driver does not expose CSI and do not offer or '
                    'attempt enable. Never claim movement, fall, or person detection from RSSI alone; the tool '
                    'never captures payloads, injects packets, or scans neighbors.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | enable'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation for opt-in sensing'}},
                    'required': ['action']}},

    {'name': 'startup_monitor',
     'description': 'Compares Windows startup programs once a week or on demand. It can list and report new '
                    'items, but never removes anything without explicit confirmation.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'inventory | compare | remove'},
                                   'name': {'type': 'STRING', 'description': 'Exact startup item name to remove'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Explicit confirmation before removal'}},
                    'required': ['action']}},

    {'name': 'system_maintenance',
     'description': 'Performs safe, lightweight Windows maintenance diagnostics. It can report idle state and '
                    'active power plan, scan possible orphan folders and crash-log directories, and remove only '
                    'explicitly confirmed paths. It never changes CPU/GPU clocks and never deletes '
                    'automatically. Use energy_saver or balanced only after explicit confirmation.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | idle | power | energy_saver | balanced | '
                                                             'scan_orphans | scan_crash_logs | cleanup'},
                                   'paths': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Exact paths to remove, only after user '
                                                            'confirmation'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'True only after explicit confirmation for '
                                                                'power-plan change or cleanup'}},
                    'required': ['action']}},

    {'name': 'resource_telemetry',
     'description': 'Consulta CPU, RAM, disco, temperatura disponível, latência e throughput observado de rede. '
                    'O modo watch é limitado e só roda quando solicitado; não mantém monitor contínuo por '
                    'padrão.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | watch | monitor'},
                                   'samples': {'type': 'INTEGER',
                                               'description': 'Quantidade de amostras, máximo 10'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Intervalo entre amostras, 0.25 a 5 '
                                                                       'segundos'}},
                    'required': []}},

    {'name': 'windows_autopilot',
     'description': 'Automação do Windows com pywinauto e visão OpenCV. Pode inspecionar janelas sem alterar '
                    'nada; cliques, digitação, atalhos, arraste e workflows exigem confirmed=true. Não preenche '
                    'senhas/credenciais automaticamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'inspect | launch | click | type | hotkey | drag | '
                                                             'workflow | vision_click'},
                                   'app_name': {'type': 'STRING', 'description': 'Aplicativo a abrir'},
                                   'title': {'type': 'STRING', 'description': 'Trecho do título da janela'},
                                   'window': {'type': 'STRING', 'description': 'Alias para title'},
                                   'control': {'type': 'STRING', 'description': 'Título do controle'},
                                   'auto_id': {'type': 'STRING', 'description': 'AutomationId do controle'},
                                   'text': {'type': 'STRING', 'description': 'Texto a digitar'},
                                   'keys': {'type': 'STRING', 'description': 'Teclas, exemplo CTRL+S'},
                                   'x': {'type': 'INTEGER', 'description': 'X de destino para drag'},
                                   'y': {'type': 'INTEGER', 'description': 'Y de destino para drag'},
                                   'steps': {'type': 'ARRAY',
                                             'items': {'type': 'OBJECT'},
                                             'description': 'Workflow com até 20 etapas'},
                                   'template': {'type': 'STRING',
                                                'description': 'Imagem de referência para vision_click'},
                                   'confidence': {'type': 'NUMBER',
                                                  'description': 'Confiança do match, 0.5 a 0.99'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para alterar o PC'}},
                    'required': ['action']}},

    {'name': 'usb_event_security',
     'description': 'Lista unidades removíveis e faz uma checagem defensiva após inserção. Pode executar somente '
                    'scripts previamente allowlisted em memory/usb_scripts e sempre exige confirmação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'drive': {'type': 'STRING', 'description': 'Unidade, ex. E:\\'},
                                   'security_script': {'type': 'STRING',
                                                       'description': 'Nome de script previamente colocado em '
                                                                      'memory/usb_scripts'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Necessário para executar o script allowlisted'}},
                    'required': []}},

    {'name': 'system_status',
     'description': 'Returns real-time system metrics: CPU usage, RAM, GPU load, CPU temperature, uptime, and '
                    'process count. Use when the user asks about computer performance, temperature, memory, or '
                    'resource usage.',
     'parameters': {'type': 'OBJECT', 'properties': {}}},

    {'name': 'performance_profile',
     'description': 'Shows the automatically selected performance profile, local CPU/RAM snapshot, and '
                    'conservative runtime limits. It never installs packages, changes clocks, kills processes, '
                    'frees memory, or writes configuration without confirmation.',
     'parameters': {'type': 'OBJECT', 'properties': {}}},

    {'name': 'resource_monitor',
     'description': 'Monitor CPU and RAM with a single reading, short sample window, or opt-in voice alerts. Use '
                    'snapshot for one reading, watch for a short window, start for voice alerts, and stop to end '
                    'them. start requires confirmed=true; the interval is bounded and never creates a hidden '
                    'loop.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'snapshot | sample | watch | start | stop | status'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Seconds between samples or alerts; 5 to '
                                                                       '300 for background alerts'},
                                   'samples': {'type': 'INTEGER',
                                               'description': 'Number of samples, from 1 to 10'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Required to start continuous voice alerts'},
                                   'thresholds': {'type': 'OBJECT',
                                                  'description': 'Optional CPU/RAM thresholds explicitly chosen '
                                                                 'by the user'}}}},

    {'name': 'work_mode',
     'description': 'Enable, disable, restore or inspect lightweight reversible modes: work, ultra_focus, game '
                    'and study. Every change to notifications or power plan requires confirmed=yes. Never '
                    'changes CPU/GPU clocks or bypasses Windows security.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'mode': {'type': 'STRING',
                                            'description': 'work | ultra_focus | game | study | restore | '
                                                           'status'},
                                   'enable': {'type': 'BOOLEAN',
                                              'description': 'Enable the selected mode; false restores the '
                                                             'previous state'},
                                   'confirmed': {'type': 'STRING',
                                                 'description': 'Use yes only after explicit user confirmation'}},
                    'required': ['mode']}},

    {'name': 'context_layout',
     'description': 'Detect or plan a lightweight desktop layout for programming, gaming, studying, or general '
                    'use. Applying changes requires explicit confirmation and never closes processes or changes '
                    'wallpaper automatically.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'detect | plan | apply'},
                                   'context': {'type': 'STRING',
                                               'description': 'auto | programming | gaming | studying | general'},
                                   'confirm': {'type': 'BOOLEAN',
                                               'description': 'Must be true to apply a plan'}}}},

    {'name': 'close_camera',
     'description': 'Closes the live camera view shown on screen. Call when user says: close camera, stop '
                    'camera, turn off camera, kamerayı kapat, kapat, creepy, etc.',
     'parameters': {'type': 'OBJECT', 'properties': {}, 'required': []}},

    {'name': 'computer_settings',
     'description': 'Controls the computer: volume, play/pause/next/previous media, brightness, window '
                    'management, keyboard shortcuts, typing text on screen, closing apps, fullscreen, dark mode, '
                    'WiFi, restart, shutdown, scrolling, tab management, zoom, screenshots, lock screen, '
                    'refresh/reload page, and reversible focus mode. Focus mode and destructive actions require '
                    'confirmation. Use for ANY single computer control command.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'Action: volume_up/down, mute, play_pause, '
                                                             'next_track, previous_track, focus_mode, '
                                                             'brightness, window or keyboard action'},
                                   'description': {'type': 'STRING',
                                                   'description': 'Natural language description of what to do'},
                                   'value': {'type': 'STRING',
                                             'description': 'Optional value: volume level, text to type, or '
                                                            'true/false for focus mode'},
                                   'enable': {'type': 'BOOLEAN', 'description': 'Enable or disable focus mode'},
                                   'confirmed': {'type': 'STRING',
                                                 'description': 'Required for focus mode, restart, shutdown: '
                                                                'yes'},
                                   'apps': {'type': 'ARRAY',
                                            'items': {'type': 'STRING'},
                                            'description': 'Optional allowlisted apps to close in focus mode'}},
                    'required': []}},

    {'name': 'power_control',
     'description': 'Consulta, agenda ou cancela desligamento/reinicialização local. Shutdown e restart exigem '
                    'confirmed=true após confirmação explícita do usuário; nunca burlar senha ou fechar '
                    'aplicativos à força.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | shutdown | restart | cancel'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para shutdown, restart e cancel'},
                                   'delay_seconds': {'type': 'INTEGER',
                                                     'description': 'Atraso de 0 a 300 segundos; padrão 30'}},
                    'required': ['action']}},

    {'name': 'skill_manager',
     'description': 'Cria e executa skills locais declarativas. Nunca executa Python, shell, drivers, downloads '
                    'ou comandos arbitrários; criar, alterar e excluir exige confirmed=true. Para entrar em um '
                    'site sem pesquisar, use uma etapa open_url com URL HTTPS completa, por exemplo '
                    "steps=[{action:'open_url',url:'https://www.google.com'}]. Use search somente quando houver "
                    "query não vazia, por exemplo {action:'search',target:'google',query:'buracos negros'}.",
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'list | create | learn | template | run | emit | '
                                                             'enable | disable | delete'},
                                   'name': {'type': 'STRING', 'description': 'Nome da skill'},
                                   'template': {'type': 'STRING',
                                                'description': 'Template pronto, por exemplo '
                                                               'code_quality_sentinel, dependency_shield, '
                                                               'failure_followup_agent ou '
                                                               'resource_drain_optimizer'},
                                   'description': {'type': 'STRING', 'description': 'Descrição curta'},
                                   'triggers': {'type': 'ARRAY',
                                                'items': {'type': 'STRING'},
                                                'description': 'Frases que podem sugerir a skill'},
                                   'steps': {'type': 'ARRAY',
                                             'items': {'type': 'OBJECT'},
                                             'description': 'Etapas declarativas sem código: open_url, search, '
                                                            'notify, timer ou '
                                                            "event={event:'afterFileEdit'|'afterDependencyInstall'|'testFailure'|'resourceAnomaly'|'securityEvent'|'manual',handler:'nome "
                                                            "allowlisted',config:{...}}"},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para criar, habilitar, desabilitar '
                                                                'ou excluir'}},
                    'required': ['action']}},

    {'name': 'evolution_manager',
     'description': 'Adaptação local supervisionada do Rafael. Registra preferências limitadas, cria propostas '
                    'declarativas, testa em simulação e só ativa ou reverte com confirmed=true. Não executa '
                    'código gerado, shell, downloads, processos, câmera, áudio ou alterações automáticas no '
                    'núcleo.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | observe | observations | propose | list | '
                                                             'test | approve | revert | reset'},
                                   'category': {'type': 'STRING',
                                                'description': 'preference | performance | general para '
                                                               'observações locais'},
                                   'key': {'type': 'STRING',
                                           'description': 'Nome curto da preferência ou observação; nunca use '
                                                          'tokens ou senhas'},
                                   'value': {'type': 'STRING', 'description': 'Valor curto da observação'},
                                   'name': {'type': 'STRING',
                                            'description': 'Nome declarativo da skill proposta'},
                                   'description': {'type': 'STRING',
                                                   'description': 'Descrição da melhoria proposta'},
                                   'triggers': {'type': 'ARRAY',
                                                'items': {'type': 'STRING'},
                                                'description': 'Frases que sugerem a skill'},
                                   'steps': {'type': 'ARRAY',
                                             'items': {'type': 'OBJECT'},
                                             'description': 'Etapas declarativas previamente permitidas pelo '
                                                            'skill_registry'},
                                   'proposal_id': {'type': 'STRING',
                                                   'description': 'ID retornado ao criar uma proposta'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para ativar, reverter ou apagar '
                                                                'observações'}},
                    'required': ['action']}},

    {'name': 'voice_rearm',
     'description': 'Rearma a escuta do Rafael sem mutar/desmutar o microfone físico. Use quando o usuário diz '
                    "que Rafael parou de ouvi-lo, por exemplo: 'volte a me ouvir', 'Rafael, me escute', 'ative "
                    "sua escuta' ou 'pode me ouvir agora'.",
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'resume | status'}},
                    'required': ['action']}},

    {'name': 'desktop_control',
     'description': 'Controls the desktop: wallpaper, wallpaper_url, organize, clean, list, stats. wallpaper_url '
                    'downloads only a validated HTTP(S) image and requires explicit confirmation.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'wallpaper | wallpaper_url | organize | clean | '
                                                             'list | stats | task'},
                                   'path': {'type': 'STRING', 'description': 'Image path for wallpaper'},
                                   'url': {'type': 'STRING', 'description': 'Image URL for wallpaper_url'},
                                   'mode': {'type': 'STRING', 'description': 'by_type or by_date for organize'},
                                   'task': {'type': 'STRING',
                                            'description': 'Natural language desktop task; generated tasks '
                                                           'return declarative JSON plans only'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Required for wallpaper_url, clean, organize, '
                                                                'task and copy operations'}},
                    'required': ['action']}},

    {'name': 'computer_control',
     'description': 'Controle de desktop por APIs normais: digitar, clicar, hotkeys, rolar, mover mouse e '
                    'capturar tela. Não instala drivers de injeção, não usa Interception, não burla anti-cheat, '
                    'não automatiza senhas e não controla telas de login.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'type | smart_type | click | double_click | '
                                                             'right_click | hotkey | press | scroll | move | '
                                                             'copy | paste | screenshot | wait | clear_field | '
                                                             'focus_window | screen_find | screen_click | '
                                                             'random_data | user_data'},
                                   'text': {'type': 'STRING', 'description': 'Text to type or paste'},
                                   'x': {'type': 'INTEGER', 'description': 'X coordinate'},
                                   'y': {'type': 'INTEGER', 'description': 'Y coordinate'},
                                   'keys': {'type': 'STRING', 'description': "Key combination e.g. 'ctrl+c'"},
                                   'key': {'type': 'STRING', 'description': "Single key e.g. 'enter'"},
                                   'direction': {'type': 'STRING', 'description': 'up | down | left | right'},
                                   'amount': {'type': 'INTEGER', 'description': 'Scroll amount (default: 3)'},
                                   'seconds': {'type': 'NUMBER', 'description': 'Seconds to wait'},
                                   'title': {'type': 'STRING', 'description': 'Window title for focus_window'},
                                   'description': {'type': 'STRING',
                                                   'description': 'Element description for '
                                                                  'screen_find/screen_click'},
                                   'type': {'type': 'STRING', 'description': 'Data type for random_data'},
                                   'field': {'type': 'STRING',
                                             'description': 'Field for user_data: name|email|city'},
                                   'clear_first': {'type': 'BOOLEAN',
                                                   'description': 'Clear field before typing (default: true)'},
                                   'path': {'type': 'STRING', 'description': 'Save path for screenshot'}},
                    'required': ['action']}},

    {'name': 'manage_monitor',
     'description': 'Add, remove, or list background monitoring topics. JARVIS checks these topics once a day '
                    "and alerts the user when there is a new development. Use 'add' when the user says 'monitor "
                    "X', 'track X', 'follow X'. Use 'remove' when the user says 'stop monitoring X'. Use 'list' "
                    'when the user asks what is being monitored. Do NOT add crypto, financial, or trading '
                    'topics.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'add | remove | list'},
                                   'topic': {'type': 'STRING',
                                             'description': "Topic to monitor or stop monitoring (e.g. 'space "
                                                            "exploration', 'AI news')"}},
                    'required': ['action']}},

    {'name': 'bluetooth_control',
     'description': 'Descobre, consulta e controla aparelhos Bluetooth. No Linux usa bluetoothctl com argumentos '
                    'fixos; no Windows abre/lista o painel oficial e nunca burla PIN ou confirmação do sistema.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | discover | info | settings | pair | '
                                                             'connect | trust | disconnect | remove'},
                                   'address': {'type': 'STRING',
                                               'description': 'Endereço AA:BB:CC:DD:EE:FF quando necessário'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita para alterar conexão'}},
                    'required': ['action']}},

    {'name': 'automation_extras',
     'description': 'Executa monitor de preço, varredura noturna segura e feedback sonoro local. Não faz git '
                    'push/pull, backup automático ou exclusão ampla sem fluxo separado e confirmação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'price_list | price_add | price_remove | '
                                                             'price_check | nightly_status | nightly_run | '
                                                             'feedback_status | feedback_set | feedback_beep'},
                                   'url': {'type': 'STRING', 'description': 'URL HTTP/HTTPS do produto'},
                                   'label': {'type': 'STRING', 'description': 'Nome curto do produto'},
                                   'target_price': {'type': 'NUMBER', 'description': 'Preço-alvo positivo'},
                                   'enabled': {'type': 'BOOLEAN',
                                               'description': 'Ativar ou desativar feedback sonoro'},
                                   'backup_path': {'type': 'STRING',
                                                   'description': 'Somente referência; nenhum backup é executado '
                                                                  'automaticamente'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita para remover, executar '
                                                                'varredura ou alterar feedback'}},
                    'required': ['action']}},

    {'name': 'power_monitor',
     'description': 'Monitora bateria/UPS local e pode agendar desligamento não forçado. Nunca mata aplicativos '
                    'e requer confirmação para iniciar worker ou desligar.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | start | stop | safe_shutdown'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita para worker ou '
                                                                'desligamento'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Intervalo mínimo de 5 segundos'}},
                    'required': ['action']}},

    {'name': 'session_continuity',
     'description': 'Exporta ou importa um pacote local de continuidade com URLs, histórico recente do terminal '
                    'e arquivos recentes. Não envia pela internet e não executa arquivos.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | export | import'},
                                   'bundle_path': {'type': 'STRING',
                                                   'description': 'Caminho local do pacote JSON'},
                                   'urls': {'type': 'ARRAY',
                                            'items': {'type': 'STRING'},
                                            'description': 'URLs abertas que devem ser incluídas'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita para ler ou gravar o '
                                                                'pacote'}},
                    'required': ['action']}},

    {'name': 'audio_routing',
     'description': 'Lista saídas de áudio e mantém um destino local por cômodo. Não finge alterar o endpoint '
                    'global sem backend compatível.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | discover | set | map_room | route_room'},
                                   'target': {'type': 'STRING', 'description': 'Nome ou índice da saída'},
                                   'room': {'type': 'STRING', 'description': 'Nome do cômodo'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação para alterar destino ou mapa'}},
                    'required': ['action']}},

    {'name': 'mobile_handoff',
     'description': 'Sincroniza o estado contextual entre Android e desktop por canal WebSocket autenticado. Atualiza, lê ou limpa um handoff local; não executa comandos recebidos.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'read | update | clear'},
                                   'source': {'type': 'STRING', 'description': 'Origem do estado, por exemplo mobile ou desktop'},
                                   'task': {'type': 'STRING', 'description': 'Tarefa atual'},
                                   'context': {'type': 'OBJECT', 'description': 'Metadados contextuais não executáveis'}},
                    'required': ['action']}},

    {'name': 'system_audio_capture',
     'description': 'Com confirmação explícita, capta o áudio reproduzido pelo Windows (chamadas, navegador, música, vídeos ou '
                    'jogos) por WASAPI loopback ou Mixagem Estéreo e o mistura com o microfone para análise em tempo real. '
                    'Não salva áudio. Use quando o usuário pedir para ouvir/analisar o que está tocando no PC.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | devices | start | stop'},
                                   'device': {'type': 'STRING',
                                              'description': 'Nome ou índice do dispositivo de saída; vazio usa '
                                                             'a saída padrão'},
                                   'duration_seconds': {'type': 'NUMBER',
                                                        'description': 'Duração opcional em segundos; 0 = até '
                                                                       'stop'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para iniciar/parar a captura de '
                                                                'áudio do computador'}},
                    'required': ['action']}},

    {'name': 'security_guardian',
     'description': 'Guardião defensivo local: combina snapshot da rede, falhas de login e inicialização. Não '
                    'captura payloads, não desbloqueia o Windows e não substitui antivírus/firewall.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | check | start | stop | panic'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para start e panic'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Intervalo do monitor de rede, mínimo 10 '
                                                                       'segundos'}},
                    'required': ['action']}},

    {'name': 'shutdown_rafael',
     'description': 'Shuts down the assistant completely. Call this when the user expresses intent to end the '
                    'conversation, close the assistant, say goodbye, or stop Jarvis. The user can say this in '
                    'ANY language. The legacy name shutdown_jarvis is also accepted internally.',
     'parameters': {'type': 'OBJECT', 'properties': {}}},

    {'name': 'light_automations',
     'description': 'Automations lightweight and local for modest PCs: clipboard channels, thermal trend, '
                    'advisory scrolling reminder, dry-run cleanup, orphan scan, fullscreen media focus and '
                    'time-based brightness. Monitoring is opt-in, changes are reversible, no tabs are closed '
                    'automatically, and destructive cleanup requires explicit confirmation.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'clipboard | thermal_trend | dopamine_guard | '
                                                             'inspect_cleanup | cleanup | orphan_scan | '
                                                             'media_focus | auto_brightness'},
                                   'clipboard_action': {'type': 'STRING',
                                                        'description': 'set | get | clear | list'},
                                   'channel': {'type': 'STRING',
                                               'description': 'Clipboard channel name, e.g. alpha'},
                                   'text': {'type': 'STRING', 'description': 'Text for a clipboard channel'},
                                   'paths': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Explicit user-provided paths only'},
                                   'older_days': {'type': 'INTEGER',
                                                  'description': 'Age threshold from 1 to 3650 days'},
                                   'samples': {'type': 'INTEGER', 'description': 'Thermal samples from 2 to 8'},
                                   'interval_seconds': {'type': 'NUMBER',
                                                        'description': 'Thermal interval from 0.5 to 10 seconds'},
                                   'mode_action': {'type': 'STRING',
                                                   'description': 'For media_focus/auto_brightness: status | '
                                                                  'start | poll/apply | stop'},
                                   'scroll_events': {'type': 'INTEGER',
                                                     'description': 'Count supplied by an explicit UI '
                                                                    'integration'},
                                   'threshold': {'type': 'INTEGER', 'description': 'Advisory scroll threshold'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Required for destructive cleanup'}},
                    'required': ['action']}},

    {'name': 'pc_audio',
     'description': 'Ouve o que está tocando no PC (vídeo, chamada, música) e transcreve offline. start liga '
                    '(pede aprovação), transcript conta o que foi dito nos últimos segundos, stop desliga e apaga. '
                    'Use quando o usuário perguntar o que ele está ouvindo ou pedir um resumo do áudio.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'start | transcript | stop | status'},
                                   'seconds': {'type': 'NUMBER', 'description': 'Janela da transcrição (padrão 120 s)'},
                                   'confirmed': {'type': 'BOOLEAN', 'description': 'Obrigatório para start'}},
                    'required': ['action']}},

    {'name': 'screen_vision',
     'description': 'Vê a tela do PC localmente (offline). read_text lê o texto da tela (OCR do Windows); '
                    'describe descreve a tela (modelo de visão do Ollama, ou o texto se não houver); '
                    'active_window diz qual programa/janela está aberto; find_text acha um texto e sua posição; '
                    'click_text clica num texto/botão visível (pede aprovação). Use quando o usuário pedir para '
                    'ver, ler ou olhar a tela.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'read_text | describe | active_window | find_text | click_text'},
                                   'text': {'type': 'STRING', 'description': 'Texto a procurar/clicar'},
                                   'question': {'type': 'STRING', 'description': 'Pergunta sobre a tela (describe)'},
                                   'index': {'type': 'INTEGER', 'description': 'Qual ocorrência clicar (0 = primeira)'}},
                    'required': ['action']}},
    __import__('actions.autostart', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.ias_stark', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.ias_stark', fromlist=['CALL_DECLARATION']).CALL_DECLARATION,
    __import__('actions.mente', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.phone_control', fromlist=['DECLARATION']).DECLARATION,
]
