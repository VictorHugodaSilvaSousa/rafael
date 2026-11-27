# Comandos do Rafael

Este documento reúne as ferramentas disponíveis no núcleo atual. Workers em segundo plano exigem `confirmed=true`; ações destrutivas, de energia, instalação, exclusão, rede doméstica e controle remoto também exigem confirmação explícita. Os comandos abaixo são nomes internos das ferramentas; normalmente o usuário pode falar em linguagem natural e o Rafael fará o roteamento.

## Identidade, memória e sessão

| Comando | Uso principal | Exemplos de ação |
|---|---|---|
| `identity_settings` | Alterar nomes locais do assistente e do usuário. | `get`, `set_assistant`, `set_user` |
| `save_memory` | Salvar apenas preferências autorizadas. | Categoria, chave e valor; nunca salvar senhas ou segredos. |
| `session_continuity` | Exportar/importar abas, terminal e arquivos recentes em pacote local. | `export`, `import`, `list`, `clear`; importação não executa conteúdo. |
| `shutdown_rafael` | Encerrar a sessão do assistente. | Usar somente quando a intenção de encerrar for explícita. |

## Computador, mídia e janelas

| Comando | Uso principal | Exemplos de ação |
|---|---|---|
| `computer_settings` | Mídia, volume, tela, foco e ações do sistema. | `play_pause`, `next_track`, `previous_track`, `volume_up`, `volume_down`, `mute`, `volume_set`, `focus_mode`, `lock`, `display_off`. |
| `light_automations` | Automações Lite locais e reversíveis. | Clipboard, tendência térmica, modo mídia em tela cheia e auto-brilho por horário. |
| `computer_control` | Controle normal de mouse e teclado. | Clicar, digitar, rolar, hotkeys e captura de tela permitida. Não usa drivers de injeção, Interception, bypass de anti-cheat ou telas de login. |
| `desktop_control` | Área de trabalho, papel de parede, organização e estatísticas. | `wallpaper`, `wallpaper_url`, `current_wallpaper`, `organize`, `list`, `stats`, `task`; tarefas geradas aceitam somente plano JSON allowlisted, e downloads/alterações exigem `confirmed=true`. |
| `media_tools` | Operações de mídia já integradas ao sistema. | Ação específica e parâmetros do arquivo ou mídia. |
| `browser_control` | Abrir navegador, abas e URLs permitidas. | `open`, `tabs`, `close`, `focus`; somente destinos validados. |
| `open_app` | Abrir aplicativos allowlisted. | Chrome, VS Code, Discord e outros cadastrados; nunca texto arbitrário de terminal. |
| `quick_search` | Abrir pesquisa direta no navegador padrão. | `target="google"` ou `target="youtube"` com `query`; a URL é codificada e aberta localmente. |
| `power_control` | Consultar, agendar ou cancelar desligamento/reinicialização. | `status`, `shutdown`, `restart`, `cancel`; shutdown/restart/cancel exigem `confirmed=true` e usam atraso curto cancelável. |
| `close_camera` | Liberar câmera após processamento. | Fechamento explícito do dispositivo de câmera. |
| `context_layout` | Organizar janelas conforme trabalho, jogo, estudo ou programação. | `status`, `apply`, `restore`; alterações devem ser reversíveis. |
| `manage_monitor` | Consultar ou controlar monitores suportados. | `status`, `on`, `off`, quando o backend do sistema permitir. |
| `audio_routing` | Descobrir saídas e mapear cômodos para dispositivos locais. | `discover`, `map_room`, `route_room`, `status`; troca real depende do backend de áudio. |

## Modos, desempenho e energia

| Comando | Uso principal | Exemplos de ação |
|---|---|---|
| `system_status` | Estado leve do sistema. | CPU, RAM, GPU, temperatura e disponibilidade. |
| `resource_monitor` | Monitoramento de CPU/RAM por amostras ou alertas de voz. | `snapshot`, `sample`, `watch`, `start`, `stop`, `status`; `start` exige `confirmed=true`, intervalo de alertas entre 5 e 300 segundos e limiares opcionais de 1 a 100%. |
| `work_mode` | Modos reversíveis de Trabalho, Ultra Foco, Jogo e Estudo. | `work`, `ultra_focus`, `game`, `study`, `restore`, `status`; requer confirmação para alterar notificações ou plano de energia. |
| `power_monitor` | Bateria, nobreak exposto pelo sistema e desligamento seguro. | `status`, `start`, `stop`, `safe_shutdown`; não encerra apps à força e não ignora senha do Windows. |
| `automation_extras` | Varredura noturna, monitor de preços e sons de feedback. | `price_add`, `price_check`, `nightly_sweep`, `feedback`; ações destrutivas ficam protegidas. |
| `system_maintenance` | Limpeza e manutenção local. | `status`, `cleanup`, `sweep`; excluir dados exige confirmação e escopo explícito. |
| `startup_monitor` | Inspecionar inicialização do sistema. | `list`, `compare`, `remove`; remoção exige nome exato e confirmação. |
| `reminder` | Lembretes locais e notificações nativas. | Criar, listar, cancelar; sem persistência remota oculta. |
| `morning_mode` | Abrir URLs de trabalho, compromissos, e-mail somente leitura e clima. | `start`, `status`; apenas URLs configuradas. |

## Segurança, presença e dispositivos

| Comando | Uso principal | Exemplos de ação |
|---|---|---|
| `security_sentinel` | Webcam, movimento e presença opt-in. | `webcam_status`, `webcam_start`, `webcam_snapshot`, `presence_start`, `presence_stop`; câmera e Telegram exigem configuração/confirmado. |
| `face_registry` | Cadastro e reconhecimento facial local advisory. | `list`, `enroll`, `recognize`, `delete`; nunca autentica, desbloqueia ou substitui senha. |
| `login_alert` | Consultar tentativas de login falhas. | Consulta somente leitura e alerta local após confirmação. |
| `proximity_status` | Presença Bluetooth/Wi-Fi do celular. | `status`, `auto_lock_check`; pode bloquear, nunca desbloquear. |
| `bluetooth_control` | Descobrir dispositivos e abrir painel oficial de pareamento. | `list`, `settings`, `status`; conexão final é concluída pelo sistema. |
| `network_sentinel` | Observar metadados de vizinhos da rede privada. | `snapshot`, `start`, `stop`, `last_event`, `allow`, `remove_allowed`; não captura conteúdo nem pacotes completos. |
| `wifi_sensing` | Verificar suporte de CSI/RSSI. | `status`, `enable` quando suportado; RSSI não é reconhecimento de pessoas ou quedas. |
| `home_assistant` | Status e integração MQTT opt-in. | `status`, `connect`, `disconnect`; nunca desbloqueia Windows. |
| `home_assistant_http` | Controlar entidade allowlisted local. | Domínio/serviço exatos e `confirmed=true`; nunca URL pública arbitrária. |
| `secure_leave` | Desligar monitor e bloquear sessão. | `confirm`/execução com confirmação; não altera senha. |

## Visão, estudo e comunicação

| Comando | Uso principal | Exemplos de ação |
|---|---|---|
| `screen_process` | Analisar uma captura de tela solicitada. | `describe`, `read`, `explain`; uma captura por solicitação. |
| `live_context` | Contexto visual temporário para aulas e PDFs. | `start`, `capture`, `status`, `stop`; opt-in, sem gravação contínua por padrão. |
| `vision_interactions` | Sinais faciais consultivos e gestos MediaPipe. | `mood`, `gesture_status`, `gesture_start`, `gesture_stop`; `mood` e `gesture_start` exigem confirmação explícita da câmera e o processamento é local quando disponível. |
| `speech_coach` | Contar vícios de linguagem em transcrição ou áudio consentido. | `analyze`, `report`, `clear`; sem gravação contínua automática. |
| `debate_simulator` | Criticar ideias e projetos como advogado do diabo. | Informar tese, premissas, riscos, contra-argumentos e testes. |
| `file_processor` | Aceitar e analisar imagens, vídeos, PDFs, documentos, planilhas, JSON, código e áudio. | `summarize`, `extract_text`, `ocr`, `transcribe`, `review`, `stats`, conforme o tipo. Não executar arquivos desconhecidos. |
| `file_controller` | Pesquisar e controlar arquivos locais dentro de escopos permitidos. | `list`, `read`, `find`, `largest`, `disk_usage`, `info` são somente leitura; `create_file`, `create_folder`, `write`, `copy`, `move`, `rename`, `delete` e `organize_desktop` exigem `confirmed=true`, paths dentro da pasta do usuário e limites de operação. |
| `send_message` | Abrir meios locais permitidos para envio manual. | Destinatário e conteúdo explícitos; não envia silenciosamente. |
| `email_digest` | Ler títulos de e-mails não lidos. | Modo IMAP somente leitura; nunca abre corpo ou anexos. |
| `web_search` | Pesquisar fontes atuais. | `news`, `research`, `price`; respeita a solicitação de fontes. |
| `weather_report` | Previsão meteorológica. | Cidade/local configurado e fonte atual. |

## Programação, jogos e conteúdo técnico

| Comando | Uso principal | Exemplos de ação |
|---|---|---|
| `code_helper` | Explicar, revisar, gerar e executar código com proteção. | `explain` pode ser somente leitura; `write`, `edit`, `run`, `build`, `optimize` e `screen_debug` exigem `confirmed=true`; execução usa intérprete allowlisted, sem shell e timeout de até 120 s. |
| `dev_agent` | Planejar projetos e abrir ambientes autorizados. | Criar estrutura, revisar arquivos e abrir VS Code; instalação exige confirmação. |
| `game_workspace` | Preparar ambiente para jogos, mods e engines. | `status`, `scan`, `workspace`, `install`; instalação sempre exige confirmação. |
| `game_updater` | Consultar/atualizar jogos suportados por launchers. | `list`, `check`, `update`, `launch`; não baixa executáveis desconhecidos sem confirmação. |
| `youtube_video` | Abrir e resumir vídeos públicos quando disponível. | `search`, `summarize`, `transcript`; respeita limites da fonte. |
| `flight_finder` | Pesquisar voos e abrir resultados. | Origem, destino, datas e filtros; compra não é executada. |
| `finance_info` | Cotações, cripto, gráficos e dados financeiros informativos. | `quote`, `crypto`, `chart`, `news`; não executa ordens nem substitui aconselhamento profissional. |

## Regras de composição segura

O Rafael pode combinar `morning_mode` com `email_digest`, `weather_report` e compromissos locais; `work_mode=study` com `file_processor`, `live_context`, `speech_coach` e `debate_simulator`; e os eventos de `power_monitor`, `network_sentinel` e `delivery_tracker` com alertas de voz. Workers não iniciam sozinhos, alertas não chamam o mesmo worker novamente e tarefas não relacionadas não são encadeadas artificialmente.

A automação não desbloqueia o Windows, não burla anti-cheat, não captura tráfego, não envia dados privados sem consentimento e não executa arquivos recebidos automaticamente. A pasta do projeto deve ser vinculada no Manus Desktop quando for necessário trabalhar diretamente nos arquivos do computador do usuário.

`power_control` nunca executa desligamento ou reinicialização por inferência ambígua. O Rafael deve pedir confirmação explícita, usar `confirmed=true` somente depois dessa confirmação e agendar a ação com atraso limitado. Para cancelar uma ação pendente, use `power_control(action="cancel", confirmed=true)`. A pesquisa direta aceita somente Google e YouTube e não fecha abas nem envia formulários.


## Configuração local e inicialização

A tela inicial agora aceita uma configuração local válida (`llm_provider`, `llm_url` e `llm_model`) sem exigir uma chave Gemini. Ao salvar o setup, o Rafael mescla apenas `os_system` e a chave informada, preservando preferências, recursos e modelos já configurados.

Atenção: o núcleo de voz ao vivo desta versão ainda usa o cliente Gemini (`google-genai`). Portanto, o modo local evita o bloqueio da tela de configuração e preserva o backend local, mas a conversa por voz ao vivo continua exigindo uma chave Gemini válida até que o backend de voz seja substituído por uma implementação local. O instalador informa essa limitação e não apresenta o modo local como suporte de voz completo.

Exemplo de configuração local:

```json
{
  "os_system": "Windows",
  "llm_provider": "ollama",
  "llm_url": "http://127.0.0.1:11434",
  "llm_model": "llama3.2:3b"
}
```

A pasta `memory` contém código necessário à inicialização e deve permanecer no pacote. Apenas arquivos de dados pessoais, como memórias JSON, bancos, imagens de cadastro, credenciais e certificados privados, devem ser excluídos da distribuição.


## Inicialização travada em INITIALISING

Se a janela abrir e o HUD permanecer em `INITIALISING`, verifique o log da janela do `start_mark.bat`. Nesta versão, o aviso `SetProcessDpiAwarenessContext() failed: Access denied` do Qt é tratado como um aviso não fatal do Windows; ele não deve impedir a interface de abrir.

O núcleo de voz ao vivo usa Gemini. Quando o arquivo de configuração está em modo local, mas não contém uma chave Gemini válida, o Rafael não tenta reconectar infinitamente: registra a limitação, muda para `SLEEPING` e preserva a interface para configuração. Para usar a voz ao vivo, preencha `config/api_keys.json` com uma chave válida; para usar somente o backend local de texto, utilize os comandos e ferramentas compatíveis com esse backend.

A configuração placeholder `COLE_SUA_CHAVE_GEMINI_AQUI` é considerada ausente. Isso evita que o programa fique em ciclo silencioso de falhas de conexão.


## Diagnóstico da voz Live e erro 1008

Se o terminal registrar `APIError: 1008` ou `GenerativeService.BidiGen`, a sessão de voz Live foi recusada pelo serviço. A configuração padrão da v15 usa `gemini-3.1-flash-live-preview`, identificado pela documentação atual do Google como modelo Live de baixa latência; configurações legadas com `models/gemini-2.5-flash-native-audio-preview-12-2025` são migradas automaticamente para esse padrão. A chave ainda precisa ter acesso ao Live API, a API precisa estar habilitada e o projeto/região podem exigir faturamento ou permissões específicas. Rafael não tenta reconectar indefinidamente: registra o modelo tentado, muda para `SLEEPING` e mantém a interface aberta.

O modelo pode ser escolhido em `config/api_keys.json`. Use o identificador simples, sem o prefixo `models/`, como no exemplo oficial do SDK:

```json
{
  "gemini_api_key": "SUA_CHAVE_REAL",
  "live_model": "gemini-3.1-flash-live-preview"
}
```

A partir da v15, o Rafael aceita uma configuração antiga com `models/`, mas remove esse prefixo automaticamente antes de abrir o WebSocket. Assim, instalações antigas não precisam ser editadas manualmente.

Use apenas um modelo Live disponível para o seu projeto e região, conforme a documentação oficial do Gemini. Se a chave não tiver acesso à API Live, o modo de texto local continua sendo a alternativa; o Rafael não deve prometer voz Live local enquanto esse backend não estiver implementado.

O diagnóstico oficial usado nesta revisão está em `gemini_live_1008_research.md`.


## Perfil Lite para PCs fracos

O template de configuração usa o perfil `lite` por padrão. Ele preserva os recursos, mas reduz a frequência de métricas e animações, carrega reconhecimento facial somente quando a câmera é usada e mantém workers de segundo plano desativados até confirmação explícita.

```json
"performance": {
  "profile": "lite",
  "metric_interval_ms": 5000,
  "metric_sample_seconds": 3.0,
  "animation_interval_ms": 33,
  "max_background_workers": 2,
  "camera_fps": 5,
  "research_max_minutes": 10
}
```

Para uma máquina mais forte, pode-se usar `balanced` ou `full`, mas isso aumenta o consumo. Não é recomendado habilitar simultaneamente câmera, MediaPipe, pesquisa profunda, monitoramento de rede, rastreamento de entregas e voz Live em um computador com pouca memória.

## Erro Gemini Live 1008

```text
Gemini Live recusou a sessão (código 1008).
```

Esse erro é tratado como falha terminal. Rafael não tenta reconectar indefinidamente: registra a causa, pausa a voz Live e mantém a interface disponível. Verifique `gemini_api_key`, `live_model`, acesso do projeto à Gemini Live API e habilitação da API. Se o computador for modesto ou o modelo Live não estiver disponível, use o modo local de texto e ative a voz somente quando houver uma configuração válida.


## Automações Lite adicionais

A ferramenta `light_automations` reúne recursos locais de baixo consumo:

```text
light_automations(action="clipboard", clipboard_action="set", channel="alpha", text="texto")
light_automations(action="clipboard", clipboard_action="get", channel="alpha")
light_automations(action="clipboard", clipboard_action="list")
light_automations(action="clipboard", clipboard_action="clear", channel="alpha")

light_automations(action="thermal_trend", samples=3, interval_seconds=2)
light_automations(action="dopamine_guard", scroll_events=60, threshold=60)
light_automations(action="inspect_cleanup", paths=["C:/Users/SeuNome/AppData/Local/Temp"], older_days=30)
light_automations(action="cleanup", paths=["C:/Users/SeuNome/AppData/Local/Temp"], older_days=30, confirmed=true)
light_automations(action="orphan_scan", paths=["C:/Users/SeuNome/AppData/Local"], confirmed=false)

# Modo mídia: habilitar uma vez, sondar automaticamente a cada 5s e desligar quando quiser
light_automations(action="media_focus", mode_action="status")
light_automations(action="media_focus", mode_action="start", confirmed=true)
light_automations(action="media_focus", mode_action="poll")
light_automations(action="media_focus", mode_action="stop", confirmed=true)

# Auto-brilho: aplica zonas dia/noite usando o relógio local
light_automations(action="auto_brightness", mode_action="status")
light_automations(action="auto_brightness", mode_action="start", confirmed=true)
light_automations(action="auto_brightness", mode_action="apply")
light_automations(action="auto_brightness", mode_action="stop", confirmed=true)
```

Os canais de clipboard ficam somente na memória do processo e não usam o clipboard do Windows automaticamente. `media_focus` identifica apenas uma janela em primeiro plano que cobre o monitor e pertence a um processo de mídia permitido, como VLC ou navegador; não captura a tela e não fecha abas. O estado de foco é reversível e apenas silencia notificações pelo mecanismo já existente. `auto_brightness` usa o horário local em três zonas (dia, noite e madrugada), ajusta o brilho quando o backend do sistema é suportado e informa claramente quando a temperatura de cor não está disponível. Nenhuma senha do Windows é alterada ou ignorada. `dopamine_guard` é apenas um lembrete; não bloqueia tela, não fecha aplicativos e não monitora o usuário ocultamente. `thermal_trend` informa a tendência dos sensores disponíveis, mas não diagnostica pasta térmica ou falha física. Limpeza é sempre dry-run primeiro e só processa caminhos informados explicitamente pelo usuário. Pastas órfãs nunca são classificadas ou apagadas automaticamente.

### Recursos não forçados nesta versão

Sonar ultrassônico por headset/microfone, underclocking por driver, aceleração automática de cooler por geolocalização, gravação de macros de teclado/mouse, injeção de input em nível de driver, auto-unlock, login em portais sensíveis e espelhamento de notificações permanecem desativados ou apenas planejados. Eles exigem hardware, permissões, autenticação ou integrações específicas e poderiam gerar risco, consumo alto ou ações irreversíveis. O Rafael deve pedir confirmação e revisão humana antes de qualquer futura implementação.


## Guardião defensivo e celular

| Comando | Uso principal | Segurança |
|---|---|---|
| `security_guardian` | Consolidar estado da rede, falhas de login e inicialização. | `status` e `check` são informativos; `start` e `panic` exigem `confirmed=true`. Não captura payloads, não desbloqueia o Windows e não substitui antivírus/firewall. |
| Painel do celular | Parear por QR/chave, enviar comandos, receber notificações e solicitar bloqueio. | LAN fica desativada por padrão; habilite explicitamente com `MARK_REMOTE_LAN=1`. O controle LAN exige token válido e payload criptografado quando esse modo estiver ativo. |
| `/api/notify` | Espelhar uma notificação autorizada para o Rafael/painel. | Requer autenticação; texto limitado a 1.000 caracteres. Leitura nativa de WhatsApp/SMS ainda depende de permissões e integração do Android/iOS. |
| `/api/panic` | Solicitar bloqueio reversível do Windows pelo celular. | Aceita somente `action=lock`; não apaga arquivos, não desliga o PC e não desbloqueia a sessão. |

Para acesso pelo celular na mesma rede, defina `MARK_REMOTE_LAN=1`, inicie o Rafael e use o endereço exibido no painel para parear. Não encaminhe a porta para a Internet. O painel possui expiração e revogação de tokens; em caso de perda do celular, use a revogação de dispositivos pelo painel.

## Skills aprendidas de forma controlada

| Comando | Uso principal |
|---|---|
| `skill_manager(action="list")` | Listar skills declarativas locais. |
| `skill_manager(action="create", name="pausa", description="Pausa curta", triggers=["me lembre"], steps=[{"action":"notify","text":"Pausa"}], confirmed=true)` | Criar uma rotina composta somente por etapas permitidas: `notify`, `timer`, `open_url` e `search`. |
| `skill_manager(action="run", name="pausa")` | Executar uma skill validada. |
| `skill_manager(action="disable", name="pausa", confirmed=true)` | Desativar uma skill. |

O Rafael pode aprender novas rotinas, mas não pode autoalterar o núcleo, instalar código arbitrário, executar `exec`, acessar senhas ou criar um worker sem limites. Skills são arquivos JSON locais, com nomes e tamanho de etapas limitados, e timers podem ser cancelados.

## Instalação leve

O `start_mark.bat` instala o **perfil Lite** por padrão, usando `requirements-lite.txt`. Câmera, MediaPipe, captura avançada e processamento multimídia ficam em `requirements-vision.txt`; escolha o perfil Full na primeira instalação ou defina `MARK_PROFILE=F` antes de executar o instalador. O perfil Lite preserva fallback e informa quando um recurso opcional não está disponível, em vez de fingir que executou.

O guardião defensivo, a integração celular e as skills controladas não transformam o Rafael em antivírus ou agente de segurança infalível. Eles reduzem riscos com allowlists, confirmação, logs e contenção reversível; mantenha o Windows Defender, firewall e atualizações ativos.


## Instalador v19 — seleção Lite/Full

O `start_mark.bat` agora usa expansão atrasada do Windows Batch e aceita `L`, `l`, `F` ou `f` corretamente. O perfil Full aponta para `requirements.txt`; o perfil Lite aponta para `requirements-lite.txt`. Antes de chamar o pip, o instalador valida que o arquivo escolhido existe, evitando o erro `Could not open requirements file: ''`.

Se o ambiente virtual já estiver instalado no perfil Lite e o usuário escolher Full depois, o instalador instala apenas os extras de visão de `requirements-vision.txt`, sem reinstalar tudo. Se ocorrer falha de rede, execute novamente o `start_mark.bat`; não é necessário apagar a pasta `.venv` antes de tentar outra vez.


## v20 — correções, desempenho e bloco de notas rápido

### Bloco de notas flutuante

O Rafael agora pode abrir uma janela local, leve e sempre visível para anotações rápidas. O conteúdo é salvo automaticamente em `memory/notes/quick_notes.txt`.

| Comando | Ação |
|---|---|
| `Rafael, abrir bloco de notas rápido` | Abre ou focaliza a janela flutuante. |
| `Rafael, anote: comprar cabo HDMI` | Abre o bloco e acrescenta a anotação. |
| `Rafael, fechar bloco de notas` | Fecha a janela; o conteúdo é salvo antes de fechar. |

A nota é tratada como texto simples. O Rafael não executa comandos, macros ou código escrito no bloco de notas.

### Criação de skills e abertura do Google

Para criar uma skill que apenas abre o Google, use uma etapa de URL, sem campo `query`:

```json
{"name":"abrir_google","commands":["entrar no Google","abrir Google"],"steps":[{"action":"open_url","url":"https://www.google.com"}]}
```

Para pesquisa, use `search` somente quando houver uma consulta explícita:

```json
{"action":"search","query":"buracos negros"}
```

### Reconhecimento facial e modo Lite

Quando o OpenCV estiver ausente, incompleto ou sem `CascadeClassifier`, o Rafael informa que o recurso de visão está indisponível e continua funcionando em modo texto. O monitor de presença e a análise de humor reutilizam a validação defensiva do registro facial.

No perfil Lite, CPU, RAM e rede continuam sendo atualizadas regularmente; GPU e temperatura são sondadas em intervalos mais espaçados para reduzir custo em computadores fracos.

### Fallback de chat

Se o Gemini Live for recusado, pausado ou desconectado, comandos digitados não são mais descartados silenciosamente. Quando `llm_provider`, `llm_url` e `llm_model` estão configurados, o Rafael tenta responder pelo backend local. Sem backend local, o painel exibe a causa e a ação necessária.

### Verificação da versão

Na pasta do projeto, execute:

```bat
python -m py_compile main.py ui.py actions\face_registry.py actions\security_sentinel.py actions\vision_interactions.py actions\skill_registry.py actions\quick_notepad.py
python -m pytest -q
```

A validação desta revisão foi concluída com **89 testes aprovados**.


## Planilhas de alunos

A ferramenta `student_spreadsheet` trabalha com arquivos XLSX locais e foi desenhada para listas escolares. Ela não executa macros, fórmulas, links externos ou código presente nas células. O arquivo padrão é `memory/spreadsheets/alunos.xlsx`, na aba `Alunos`, com as colunas `id`, `nome`, `matricula`, `turma`, `email`, `telefone`, `data_nascimento`, `nota`, `faltas`, `status` e `observacoes`.

| Comando natural | Operação |
|---|---|
| `Rafael, crie uma planilha de alunos` | Cria a planilha padrão. |
| `Rafael, mostre os alunos` | Lista até 25 registros e informa se há mais linhas. |
| `Rafael, procure a matrícula 2026-001` | Busca um registro por coluna e valor exatos. |
| `Rafael, adicione a aluna Ana na turma 8A com nota 9` | Adiciona uma linha sem alterar as demais. |
| `Rafael, altere a nota da matrícula 2026-001 para 10` | Atualiza somente o registro correspondente. |
| `Rafael, remova a matrícula 2026-001` | Primeiro localiza o aluno e solicita confirmação explícita antes de apagar. |

Cada alteração gera um backup local com data e hora no mesmo diretório da planilha. Para evitar ambiguidades, alterações e exclusões devem usar a matrícula sempre que possível. Se mais de um aluno corresponder ao filtro, o Rafael não altera nada até que o usuário indique exatamente um registro ou confirme a remoção de todos.

Também é possível informar um caminho diferente e colunas personalizadas. Para registros complexos, a ferramenta usa um objeto JSON interno, por exemplo `{"nome":"Ana","matricula":"2026-001","turma":"8A","nota":9.5}`. Recomenda-se armazenar somente os dados escolares necessários e não colocar senhas, tokens ou informações que não sejam necessárias à finalidade da lista.


## Importação de nomes de arquivos para planilhas

A ferramenta `student_import` aceita como origem arquivos `CSV`, `XLSX`, `HTML/HTM`, `JSON`, `ODS` e `PDF` com texto selecionável. Ela extrai nomes de forma local, ignora duplicatas sem diferenciar maiúsculas e minúsculas e pode acrescentá-los a um destino `XLSX`, `CSV` ou `ODS`. Um PDF escaneado como imagem pode não conter texto extraível; nesse caso, o Rafael informa que não encontrou nomes confiáveis e não inventa dados.

O fluxo recomendado é sempre começar por uma prévia. Por exemplo, diga `Rafael, analise os arquivos exportados e mostre os nomes`, ou use internamente `student_import` com `action=preview` e `source_files=[...]`. A prévia não modifica nenhuma planilha. Depois de conferir os nomes e enviar o modelo, use `action=run` com `destination_path`, `destination_sheet` e, se necessário, `destination_name_column`, sempre com confirmação explícita.

| Comando natural | Operação |
|---|---|
| `Rafael, analise este CSV, Excel, HTML, JSON, ODS ou PDF e mostre os nomes` | Executa uma prévia local sem alterar arquivos. |
| `Rafael, coloque esses nomes no modelo Excel que enviei` | Preenche o modelo após confirmação, preservando as outras colunas. |
| `Rafael, use a aba Lista e a coluna Nome completo` | Define explicitamente a aba e o cabeçalho do destino. |
| `Rafael, configure a importação diária com estes arquivos e este modelo` | Salva a configuração, mas não ativa o agendamento. |
| `Rafael, agende a importação diária para 18:30` | Solicita confirmação e cria uma tarefa limitada no Windows. |
| `Rafael, mostre o status da importação diária` | Consulta se o agendamento está ativo. |
| `Rafael, mostre o histórico das importações` | Exibe horário, quantidade processada e quantidade adicionada, sem listar os nomes. |
| `Rafael, cancele a importação diária` | Desativa a tarefa recorrente. |

Antes de modificar um destino existente, o Rafael cria um backup com data e hora no mesmo diretório. O modelo original não é substituído por outro formato, não são executadas macros, fórmulas, links, scripts ou códigos dos arquivos, e a rotina diária roda no usuário atual do Windows, sem SYSTEM ou elevação. A tarefa diária é opt-in e nunca deve ser ativada sem confirmação explícita.


## Atualização automática quando um arquivo é recebido

Depois de enviar o modelo Excel, configure uma única vez a atualização automática. O Rafael salvará o caminho do modelo, a aba e a coluna de nomes; a partir daí, quando um arquivo novo for enviado pelo painel do celular ou selecionado/arrastado pela interface do PC, ele analisará o arquivo fora do loop de áudio, removerá nomes já existentes e acrescentará somente registros novos.

| Comando natural | Operação |
|---|---|
| `Rafael, configure a atualização automática usando o modelo C:\\...\\alunos.xlsx` | Mostra a confirmação necessária e, após `sim`, ativa o modo opt-in. |
| `Rafael, use a aba Lista e a coluna Nome completo no modo automático` | Define o mapeamento do modelo e da origem quando os cabeçalhos não forem padrão. |
| `Rafael, mostre o status da atualização automática` | Informa se está ativa, o destino e quantos arquivos já foram processados, sem exibir nomes. |
| `Rafael, desative a atualização automática` | Interrompe alterações futuras; exige confirmação explícita. |
| `Rafael, envie este CSV para a planilha` | Com o modo ativo, o arquivo recebido é analisado e o modelo é atualizado automaticamente. |

O modo automático não observa pastas continuamente, não inicia um worker permanente e não processa o mesmo arquivo duas vezes pela mesma assinatura de caminho, tamanho e data de modificação. Cada alteração cria backup antes da gravação; arquivos acima do limite, abas inexistentes, nomes não confiáveis ou modelos inválidos não alteram a planilha. O modelo deve ser enviado por você e configurado conscientemente antes da ativação. Para trocar o modelo, desative o modo, configure o novo destino e confirme novamente.

A automação preserva os demais dados e colunas do modelo, registra apenas metadados resumidos no histórico e não grava os nomes dos alunos no log. Os formatos aceitos para esse fluxo são `CSV`, `XLSX`, `HTML/HTM`, `JSON`, `ODS` e `PDF` com texto selecionável; PDF escaneado exige OCR separado e não é preenchido com nomes inventados.

### Perfil Lite e desempenho

O modo automático é acionado por evento de arquivo recebido e processa uma fonte por vez com lock assíncrono, limite de tamanho e deduplicação. Ele não mantém varredura contínua, não cria um processo extra e executa a leitura pesada em uma thread de trabalho temporária para manter a interface e a voz responsivas.

Nunca ative esse modo apontando para uma planilha compartilhada, sincronizada ou de terceiros sem conferir o modelo. O backup deve ser mantido no mesmo diretório do destino e revisado periodicamente.


## Desenvolvimento de jogos, código, animações e mods — v24

O Rafael possui a ferramenta especializada `game_development`, voltada para projetos leves e seguros. Ela não executa código, não instala engines e não baixa assets automaticamente.

| Comando natural | Ação usada | Resultado |
|---|---|---|
| `Rafael, planeje meu jogo de plataforma em Godot` | `action=plan, engine=godot` | Cria `PLAN.md` e `STRUCTURE.md` com escopo, arquitetura, marcos e riscos. |
| `Rafael, crie a base do meu jogo 2D em Godot` | `action=scaffold, engine=godot` | Cria uma base mínima com `project.godot`, cena e scripts iniciais. |
| `Rafael, prepare animações para Unity` | `action=animation, engine=unity` | Cria um controlador inicial para estados idle, walk e run. |
| `Rafael, gere um script de animação para Blender` | `action=animation, engine=blender` | Cria um script pequeno e revisável para keyframes no Blender. |
| `Rafael, crie um template de mod para meu jogo` | `action=mod_template` | Cria `mods/README.md`, `manifest.json` e `CHANGELOG.md`. |
| `Rafael, revise os riscos do projeto` | `action=review` | Faz uma varredura estática, sem executar arquivos, procurando shell inseguro, execução dinâmica, APIs nativas e marcadores pendentes. |
| `Rafael, verifique a sintaxe Python do jogo` | `action=check` | Analisa a sintaxe Python local sem executar o projeto. |

As engines aceitas são `godot`, `unity`, `blender`, `babylon`, `phaser` e `generic`. Godot é a opção recomendada para projetos 2D/3D leves e protótipos locais; Unity atende projetos C# baseados em componentes; Blender atende scripts de assets e animação; Babylon.js e Phaser atendem jogos web.

Para editar arquivos específicos, use `code_helper` depois do planejamento e confirme explicitamente a gravação. O `code_helper` cria backup `.bak` quando substitui um arquivo; execução e build também exigem confirmação, aceitam somente intérpretes allowlisted, argumentos limitados e timeout máximo de 120 segundos. Para projetos grandes com vários arquivos, use `dev_agent`; instalação de dependências, abertura do VS Code e execução do projeto exigem confirmação explícita. O Rafael não deve burlar DRM, autenticação, anti-cheat, licenças ou sistemas de proteção, nem usar injeção de input em jogos.


## Desenvolvimento de jogos avançado — v25

A versão v25 amplia o modo `game_development` para um pipeline de produção leve, revisável e orientado a uma vertical slice. O Rafael continua local-first: criar documentação e arquivos de projeto não executa código, não instala engine, não baixa assets e não altera arquivos existentes sem `overwrite=true` autorizado.

| Comando natural | Ação usada | Resultado |
|---|---|---|
| `Rafael, crie uma vertical slice de plataforma em Godot` | `action=prototype, engine=godot` | Cria `PROTOTYPE_SCOPE.md`, `TECHNICAL_DESIGN.md` e `tests/VERTICAL_SLICE_CHECKLIST.md`. |
| `Rafael, faça o scaffold completo em Unreal 5` | `action=full_scaffold, engine=unreal 5` | Cria estrutura Unreal, planejamento, personagem, mapa, animação, assets, performance, QA e mods revisáveis. |
| `Rafael, gere o pipeline de produção do meu jogo Phaser` | `action=quality, engine=phaser` | Cria pipeline, plano de animação, triagem de bugs, manifesto de assets e smoke tests. |
| `Rafael, revise o projeto de Babylon.js` | `action=review, engine=babylon.js` | Faz revisão estática de arquivos Python, sem executar o projeto. |
| `Rafael, valide a sintaxe do projeto` | `action=check` | Analisa arquivos Python locais e informa erros sem executar código. |
| `Rafael, crie um template de personagem 3D para Unity` | `action=character, engine=unity` | Cria controlador e estados iniciais para integração manual com o Animator. |
| `Rafael, prepare o mapa básico para Godot` | `action=map, engine=godot` | Cria estrutura de nível e orientação de tilemap para revisão na engine. |
| `Rafael, crie um template de mod seguro` | `action=mod_template, engine=unity` | Gera manifesto e changelog sem instruções de bypass, injeção ou DRM. |

### Ações e aliases aceitos

As ações `production`, `qa` e `pipeline` são aliases de `quality`. As ações `prototype`, `vertical_slice` e `slice` geram o mesmo pacote de escopo controlado. As ações `review` e `debug` fazem análise estática; `check`, `test` e `validate` fazem validação de sintaxe Python. Os aliases de engine incluem `Godot 4`, `godot engine`, `Unity`, `Unreal 5`, `Blender 4`, `Phaser.js`, `Babylon.js` e `babylon js`.

### Fluxo recomendado

Comece com `plan` ou `prototype` para limitar o escopo; depois use `scaffold` ou `full_scaffold`; revise os arquivos com `review` e `check`; só então abra a engine ou instale dependências por uma ação separada que peça confirmação. Para PC fraco, mantenha a cena inicial pequena, use o manifesto de assets, meça CPU/RAM antes de ativar efeitos e preserve o perfil Lite.

O pipeline cria apenas fontes, documentos e configurações. O Rafael não executa scripts gerados, não baixa modelos ou texturas, não instala Godot/Unity/Unreal/Blender, não manipula anti-cheat e não modifica arquivos preexistentes por padrão. Mods são tratados como extensões autorizadas pelo usuário, respeitando a licença do jogo e as regras do servidor.


## Criação local de fotos, imagens e vídeos

A ferramenta `media_tools` agora cria imagens conceituais e vídeos locais leves sem enviar prompts, arquivos ou imagens para a Internet. No perfil Lite, a criação de imagem usa Pillow e a criação de vídeo usa OpenCV opcional; o vídeo é uma montagem MP4/AVI com movimento suave a partir de imagens fornecidas ou de uma arte local gerada pelo prompt.

| Comando natural | Operação |
|---|---|
| `Rafael, crie uma imagem de um dragão azul em uma cidade futurista` | Gera uma composição visual local em PNG na pasta `memory/media/generated`. |
| `Rafael, crie uma imagem 16:9 com o título Demo e subtítulo Modo Lite` | Cria uma arte local com dimensões limitadas para proteger PCs fracos. |
| `Rafael, transforme estas imagens em um vídeo de 10 segundos` | Monta um vídeo MP4 local usando as imagens informadas. |
| `Rafael, crie um slideshow em AVI com estas fotos` | Usa o codec AVI quando MP4 não estiver disponível. |
| `Rafael, analise o vídeo e extraia um quadro no segundo 3` | Mantém as ações `analyze` e `frame` já existentes. |

Exemplos internos:

```text
media_tools(action="create_image", prompt="dragão azul em uma cidade futurista", output_path="memory/media/dragao.png", width=1280, height=720)
media_tools(action="create_video", prompt="apresentação de conceito", image_paths=["foto1.png", "foto2.png"], output_path="memory/media/apresentacao.mp4", seconds=10, fps=12)
media_tools(action="analyze", path="memory/media/apresentacao.mp4")
media_tools(action="frame", path="memory/media/apresentacao.mp4", output_path="memory/media/quadro.png", second=3)
```

A criação local não é uma geração fotorrealista por IA: ela produz uma composição visual determinística, útil para conceitos, cards, fundos, thumbnails e protótipos. Para imagens fotorrealistas, personagens consistentes ou vídeos generativos com IA, será necessário configurar separadamente um provedor externo e autorizar o envio do prompt ou do arquivo. O Rafael não ativa esse caminho automaticamente.

Os limites locais são intencionais: imagens até 1.920×1.080, vídeos de 1 a 60 segundos e 6 a 24 FPS. Arquivos existentes não são sobrescritos por padrão. Para substituir um arquivo, primeiro confirme explicitamente e só então use `overwrite=true` com `confirmed=true`. O Rafael nunca executa código contido em arquivos, não baixa executáveis e não envia mídia sem consentimento.


## Conteúdo para TikTok, YouTube e Shorts

O comando `content_creator` cria localmente um pacote de publicação com até cinco títulos, descrição, legenda, hashtags relacionadas, gancho, roteiro, chamada para ação, aviso de conteúdo sintético e checklist de revisão. Ele não publica, não compra anúncios, não compra seguidores, não automatiza comentários e não promete viralização ou renda.

| Comando | Finalidade | Observação |
|---|---|---|
| `content_creator(action="generate", topic="...", platform="tiktok")` | Criar títulos, descrição, hashtags e roteiro para TikTok | Usa o LLM local configurado ou fallback local leve |
| `content_creator(action="generate", topic="...", platform="youtube")` | Preparar vídeo longo ou conteúdo de canal | Inclui descrição mais completa e CTA moderado |
| `content_creator(action="generate", topic="...", platform="youtube_shorts")` | Preparar um Short vertical | Inclui `#Shorts` e títulos curtos |
| `content_creator(action="checklist", platform="youtube")` | Revisar originalidade, direitos e aviso de IA | Somente leitura; não publica |

Exemplos naturais: “Rafael, crie cinco títulos e uma descrição para um vídeo sobre jogos leves em Godot”, “Rafael, prepare hashtags relacionadas para um Short de programação”, “Rafael, faça um roteiro educativo de 60 segundos para TikTok” e “Rafael, mostre o checklist antes de publicar”.

O Rafael deve tratar hashtags como descritores relevantes, não como promessa de alcance. O conteúdo precisa ser original ou apresentar transformação, comentário ou valor substancial; músicas, imagens, vozes e clipes precisam ter licença ou autorização; e conteúdo gerado ou alterado por IA deve ser sinalizado quando a plataforma ou o contexto exigir. A revisão humana é obrigatória antes de qualquer upload.

Fontes oficiais consultadas: [TikTok Creator Rewards](https://support.tiktok.com/en/business-and-creator/creator-rewards-program/creator-rewards-program), [YouTube para criadores](https://www.youtube.com/creators/resources/) e [orientação do TeamYouTube sobre conteúdo reutilizado](https://support.google.com/youtube/community-guide/271248162/%F0%9F%94%8E-faq-reused-content-youtube-s-partner-program?hl=en).


## Mentoria de programação — Mestre Programador

| Comando | Uso principal | Parâmetros úteis |
|---|---|---|
| `programming_mentor` | Ensinar programação de forma didática, revisar código, diagnosticar erros, comparar abordagens, montar roteiros e criar exemplos/exercícios. | `mode`, `topic`, `language`, `level`, `code`, `file_path`, `error`, `approach_a`, `approach_b`, `use_local_llm` |
| `programming_mentor(mode="teach")` | Explicar conceitos com definição, analogia, exemplos progressivos, erros comuns e verificação de entendimento. | Exemplo: `topic="listas e dicionários"`, `language="python"`, `level="iniciante"` |
| `programming_mentor(mode="review")` | Revisar código com foco pedagógico em correção, legibilidade, segurança, desempenho e testes faltantes. | Envie `code` ou um `file_path` textual; não salva alterações. |
| `programming_mentor(mode="debug")` | Diagnosticar uma mensagem de erro ou comportamento inesperado, explicar a causa provável e propor testes. | `error`, `code`, `topic`; nunca afirma execução não realizada. |
| `programming_mentor(mode="quiz")` | Criar exercício ou pergunta progressiva com requisitos, dicas, casos de teste e gabarito separado. | `topic`, `language`, `level` |
| `programming_mentor(mode="compare")` | Comparar duas abordagens, linguagens ou tecnologias por clareza, desempenho, manutenção, segurança e dependências. | `topic`, `approach_a`, `approach_b` |
| `programming_mentor(mode="roadmap")` | Montar um caminho de aprendizagem com pré-requisitos, exercícios, projeto curto e critérios de conclusão. | `topic`, `language`, `level` |
| `programming_mentor(mode="snippet")` | Gerar um exemplo mínimo e comentado sem salvar ou executar. | `topic`, `language` |

Exemplos de pedidos em linguagem natural:

```text
Rafael, ensine funções em Python como para iniciante, com uma analogia e um exercício.
Rafael, revise este código JavaScript e explique primeiro os problemas mais importantes.
Rafael, diagnostique este erro: TypeError: cannot read properties of undefined.
Rafael, crie um exercício de GDScript sobre estados de personagem.
```

A mentoria trabalha em **modo somente leitura por padrão**. Ela não cria ou altera arquivos, não executa código, não compila, não instala pacotes e não abre programas. O modo `use_local_llm=true` usa somente um servidor LLM local que já esteja disponível; ele não inicia automaticamente um servidor nem envia o conteúdo para um endpoint remoto. Sem LLM local, Rafael usa um fallback leve e honesto, sem inventar bugs ou resultados.

Ao revisar um arquivo, o Rafael bloqueia nomes e pastas relacionados a `.env`, tokens, chaves, credenciais, certificados e segredos. Para mudar arquivos ou executar um teste, o usuário deve fazer um pedido separado e fornecer confirmação explícita; nesse caso, aplicam-se as proteções do `code_helper`, incluindo backup, allowlist e ausência de `shell=True`, `os.system()` ou execução dinâmica.


## Base especialista em programação e tecnologia

O `technology_mentor` consulta uma base local leve antes de depender de pesquisa externa. Ela cobre lógica de programação, Python, JavaScript/TypeScript, C/C++, C#/.NET, Java, Go, Rust, HTML/CSS, SQL, Git, GitHub, arquitetura, testes, segurança, DevOps, Linux, Windows, redes, dados, IA, desenvolvimento de jogos e métodos de aprendizagem.

| Comando | Finalidade | Parâmetros úteis |
|---|---|---|
| `technology_mentor(mode="overview")` | Mostrar o mapa das áreas que o Rafael conhece localmente. | Nenhum parâmetro obrigatório. |
| `technology_mentor(mode="teach", topic="...", level="iniciante")` | Ensinar um conceito usando a base local, com fundamentos, armadilhas e prática. | `topic`, `language`, `level`, `category` |
| `technology_mentor(mode="search", topic="...")` | Localizar tópicos e resumos sem executar nada. | `topic`, `query`, `category` |
| `technology_mentor(mode="git", topic="...")` | Explicar Git, commits, branches, conflitos, merge, rebase e segurança. | `topic`, `level` |
| `technology_mentor(mode="github", topic="...")` | Explicar issues, pull requests, Actions, releases, permissões e secrets. | `topic`, `level` |
| `technology_mentor(mode="compare", approach_a="Python", approach_b="JavaScript")` | Comparar tecnologias pelos critérios de clareza, desempenho, manutenção, segurança e dependências. | `approach_a`, `approach_b`, `topic` |
| `technology_mentor(mode="roadmap", topic="desenvolvimento web")` | Criar um caminho de estudo com fundamentos, prática, projeto, testes e critérios de conclusão. | `topic`, `language`, `level` |
| `technology_mentor(mode="quiz", topic="listas em Python")` | Criar exercício, requisitos, dicas e casos de teste. | `topic`, `language`, `level` |
| `technology_mentor(mode="snippet", topic="validação de entrada", language="python")` | Mostrar um exemplo mínimo comentado sem salvar nem executar. | `topic`, `language` |

Exemplos naturais: “Rafael, mostre tudo que você sabe sobre Git”, “Rafael, compare Godot e Unity para meu PC fraco”, “Rafael, faça um roadmap para eu aprender Python e GitHub”, “Rafael, explique recursão como para iniciante”, “Rafael, me dê um exercício de lógica” e “Rafael, o que devo estudar para criar APIs seguras?”.

A base é local e curada, mas não representa conhecimento infinito. Para APIs, releases, vulnerabilidades, preços, políticas, licenças e comandos que possam mudar, o Rafael deve avisar quando precisa consultar uma fonte atual. A consulta não faz commit, push, merge, reset, publicação, instalação ou alteração de repositório. Essas ações exigem confirmação explícita e usam fluxos separados e protegidos.
