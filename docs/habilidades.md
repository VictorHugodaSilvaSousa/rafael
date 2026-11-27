# Habilidades do Rafael

**130 habilidades** em 6 categorias.

Lista gerada a partir do catálogo de ferramentas (`legacy/v164/core/tool_catalog/`) por `scripts/gerar_habilidades.py`. Cada habilidade é uma ferramenta que o modelo pode pedir; **quem decide se ela roda é o código do Rafael**: ferramentas sensíveis passam pela aprovação humana (veja o README).

## Agentes e orquestração (3)

Planejam e executam tarefas compostas, em etapas e em paralelo.

| Habilidade | O que faz |
|---|---|
| `agent_orchestrator` | Orquestrador modular para combinar as novas capacidades do Rafael: fusão de contexto, planejamento de tarefas, roteamento de intenção, estado persistente, inteligência un... |
| `rafael_engine_v2` | Motor operacional v2 do Rafael. |
| `super_agent` | Cérebro de tarefas do Rafael: planeja tarefas compostas, cria dependências, executa etapas de análise em paralelo com limite adaptativo, valida resultados, mantém estado ... |

## Comunicação, web e conectividade (17)

Web, e-mail, mensagens, monitores de sites e ponte com o celular.

| Habilidade | O que faz |
|---|---|
| `background_mode` | Ativa ou desativa o modo segundo plano de baixo consumo do Rafael. |
| `browser_control` | Controls any web browser. |
| `connected_assistance` | Prepares safe previews for web research, HTTPS forms, meeting notes and email drafts. |
| `conversation_delegate` | Gerencia conversas delegadas de forma controlada. |
| `delivery_tracker` | Salva e consulta códigos de rastreio. |
| `email_digest` | Reads only the subjects of recent unread emails through configured IMAP in read-only mode; never marks messages read or reads bodies. |
| `intelligent_recorder` | Gravação inteligente local: captura tela, microfone e áudio do computador separadamente e, ao finalizar, gera MP4 quando ffmpeg estiver disponível e um relatório com trec... |
| `mobile_companion` | Controls the optional Android-to-PC bridge. |
| `morning_mode` | Opens configured work tabs and prepares a lightweight morning brief with local calendar commitments, unread email subjects, and a weather query. |
| `nead_student_monitor` | Monitora o NEAD IFB (Moodle) usando Web Services quando configurados e, como fallback, um perfil de navegador persistente autenticado pelo usuário. |
| `open_app` | Opens any application on the computer. |
| `quick_search` | Abre uma pesquisa direta no navegador padrão. |
| `rafael_command_center` | Mostra e organiza as habilidades locais do Rafael em pacotes: Central do PC, Proteção, Produtividade, Estudo e criação, Celular e casa, e Evolução supervisionada. |
| `send_message` | Sends a text message via WhatsApp, Telegram, or other messaging platform. |
| `site_change_monitor` | Monitora a página pública do IFB Campus Brasília e detecta novas publicações. |
| `weather_report` | Gives the weather report to user |
| `web_search` | Searches the web. |

## Programação, arquivos e dados (13)

Código, arquivos, planilhas, mentoria técnica e pesquisa no GitHub.

| Habilidade | O que faz |
|---|---|
| `app_builder` | Cria sites e aplicativos leves por templates locais, sem token, sem instalar dependências, sem iniciar workers e sem executar o código. |
| `capability_status` | Consulta somente leitura do perfil de desempenho, workers configurados e dependências opcionais. |
| `code_helper` | Writes, edits, explains, runs, or builds code files. |
| `dev_agent` | Plans complete multi-file projects. |
| `file_controller` | Manages files and folders. |
| `file_processor` | Processes any file that the user has uploaded or dropped onto the interface. |
| `github_research` | Pesquisa somente leitura no GitHub para aprender com projetos reais: action=repos busca repositórios por estrelas, action=issues busca issues (ótimo para soluções de erro... |
| `programming_mentor` | Mentor de programação somente leitura: explica conceitos, revisa código, diagnostica erros, compara abordagens, monta roteiros e cria exercícios/exemplos. |
| `spreadsheet_pipeline` | Compara nomes extraídos de arquivos locais com uma planilha XLSX, mostra novos registros e duplicados sem alterar o destino, e delega a aplicação confirmada ao importador... |
| `student_activity_audit` | Analisa RAR/ZIP, pasta, CSV/XLS/XLSX e PDFs de relatórios/visualizações de cursos por disciplina. |
| `student_import` | Extrai nomes localmente de CSV, XLSX, HTML, JSON, ODS e PDF e acrescenta os nomes a uma planilha XLSX, CSV ou ODS. |
| `student_spreadsheet` | Gerencia planilhas XLSX locais de alunos sem executar macros, fórmulas, links externos ou código. |
| `technology_mentor` | Especialista local e somente leitura em programação, lógica, linguagens, Git, GitHub, arquitetura, testes, segurança, redes, DevOps, dados, IA, desenvolvimento de jogos, ... |

## Mídia e jogos (18)

Imagens, vídeo, criação de jogos, mods e copiloto de jogo.

| Habilidade | O que faz |
|---|---|
| `content_creator` | Cria localmente pacotes de conteúdo para TikTok, YouTube e Shorts com títulos, descrição, legenda, hashtags, gancho, roteiro, CTA e checklist de revisão. |
| `face_registry` | Manages the local face registry. |
| `game_buddy` | Copiloto de jogo que só observa (não controla). |
| `game_development` | Especialista seguro em criação de jogos 2D e 3D, programação, personagens, mapas, animações, assets e mods. |
| `game_environment` | Cria sob demanda pacotes leves de ambiente para jogos: paisagens, cenários exploráveis, cidades, cavernas, masmorras, arenas e labirintos, com mapa lógico, prévia SVG, gu... |
| `game_media` | Gera pacotes de mídia para jogos sob demanda: imagens conceituais locais, storyboard de vídeo quando disponível e briefing musical. |
| `game_production` | Coordena uma produção local de conteúdo para jogos: personagem, NPC, arma, item, cenário, partículas e capa, com atlas/sprites PNG reais, mapa lógico, manifesto de import... |
| `game_profiles` | Cria perfis locais de jogos, faz diagnóstico pontual de CPU/RAM/disco e prepara backup de saves. |
| `game_studio` | Estúdio leve para planejar e prototipar jogos: gênero, narrativa, trilogia, personagens, batalhas, animação, música e programação. |
| `game_updater` | THE ONLY tool for ANY Steam or Epic Games request. |
| `game_workspace` | Helps with game development and modding. |
| `leisure_hub` | Lazer offline. |
| `media_tools` | Analisa imagens e vídeos locais com metadados e amostragem leve; cria miniaturas, quadros, imagens conceituais e vídeos MP4/AVI a partir de imagens usando processamento l... |
| `minecraft_bot` | Bot que joga Minecraft junto com o usuário, só em mundo dele (127.0.0.1 ou rede local; single-player precisa estar aberto para a rede). |
| `minecraft_studio` | Estúdio Minecraft (Java 26.3). |
| `screen_process` | Captures the screen or webcam image and lets you analyze it. |
| `show_image` | Mostra na tela uma imagem do que o usuário pedir (ex.: "quero ver uma vaca"). |
| `youtube_video` | Controls YouTube. |

## Produtividade e conhecimento (30)

Escrita, estudo, planejamento, memória, pesquisa profunda e decisões.

| Habilidade | O que faz |
|---|---|
| `academic_workspace` | Analisa PDFs, DOCX, CSV e Excel de materiais acadêmicos/IFB/SUAP, extrai conteúdo, identifica indicadores numéricos, faltas, notas e estrutura de planilhas. |
| `agent_memory` | Memória de longo prazo do Rafael. |
| `agent_skills` | Skills aprendidas pelo Rafael (procedimentos reutilizáveis). |
| `autonomous_goal` | Executa um objetivo de várias etapas em segundo plano, de forma autônoma (planeja, usa as ferramentas, confere e relata). |
| `context_capsule` | Cápsula de contexto explícita e local para guardar objetivo, decisões, arquivos, pendências e preferências de uma sessão. |
| `daily_life` | Dia a dia do usuário, tudo local. |
| `daily_planner` | Planejador diário local e leve para tarefas, prioridades, sessões de foco/estudo e resumo do dia. |
| `database_expert` | Especialista em bancos de dados: PostgreSQL, MySQL/MariaDB, SQLite, SQL Server, Oracle, MongoDB, Redis, Cassandra, Elasticsearch e Neo4j. |
| `debate_simulator` | Estrutura uma crítica adversarial equilibrada de uma ideia, com hipóteses, riscos, contra-argumentos e experimento de validação. |
| `decision_matrix` | Compara de 2 a 8 opções localmente por média ponderada. |
| `escrever` | Escreve um texto pedido num arquivo e abre; com destino=aqui, cola no campo onde o usuário está escrevendo (chat, e-mail, doc). |
| `finance_info` | Provides read-only market information: stock/ETF/crypto quotes, historical snapshots and local price alerts. |
| `first_principles_decon` | Decompõe uma meta em fatos, suposições, restrições, perguntas fundamentais e microtarefas reversíveis. |
| `flight_finder` | Searches Google Flights and speaks the best options. |
| `income_advisor` | Orienta de forma somente leitura sobre formas de gerar renda, YouTube, freelancing, produtos digitais e investimentos. |
| `knowledge_vault` | Cofre de conhecimento local que indexa pastas autorizadas somente sob demanda, pesquisa por relevância e suporta textos, código e PDF quando disponível. |
| `live_context` | Mantém contexto visual local e temporário para aulas/PDFs. |
| `proactive_helper` | Ajuda sem o usuário pedir: olha a tela de tempos em tempos (e o áudio do PC, se o pc_audio já estiver ligado) e fala no balão só quando vê erro, travamento, tarefa repeti... |
| `project_organizer` | Analisa pastas (analyze: identifica o tipo, estrutura e problemas, só leitura), organiza arquivos e projetos com inventário, espaço, duplicados, prévia por extensão, cria... |
| `quick_notepad` | Abre ou fecha o bloco de notas rápido flutuante do Rafael. |
| `reminder` | Lembretes no Agendador do Windows com aviso na tela, voz e bipe. |
| `research_dossier` | Executa pesquisa profunda somente quando solicitada, reúne síntese, data de referência, URLs identificadas, limitações e pode salvar um Markdown local. |
| `research_report` | Pesquisa e produção de relatórios locais. |
| `rotinas` | Rotinas = sequências de ferramentas que rodam por nome, frase ou horário (ex.: modo estudo). |
| `route_planner` | Monta um trajeto e mostra um mapa flutuante do caminho. |
| `save_memory` | Save an important personal fact about the user to long-term memory. |
| `scheduled_task` | Tarefas que o Rafael executa sozinho em horários (enquanto estiver aberto). |
| `speech_coach` | Analisa uma transcrição fornecida pelo usuário e conta vícios de linguagem. |
| `study_coach` | Tutor de estudos local, com planos, materiais catalogados, flashcards, revisão espaçada, quiz adaptativo e debate socrático. |
| `work_toolkit` | Kit de trabalho offline. |

## Sistema, segurança e automação (49)

Controle do computador, celular Android, monitoramento, segurança defensiva e a equipe de IAs.

| Habilidade | O que faz |
|---|---|
| `advanced_operations` | Hub leve para automação avançada do Rafael. |
| `audio_routing` | Lista saídas de áudio e mantém um destino local por cômodo. |
| `automation_extras` | Executa monitor de preço, varredura noturna segura e feedback sonoro local. |
| `autostart` | Inicia o Rafael junto com o Windows, escondido na bandeja (modo segundo plano). |
| `bluetooth_control` | Descobre, consulta e controla aparelhos Bluetooth. |
| `capability_evolution` | Laboratório local de evolução supervisionada. |
| `chamar_agente` | Chama um agente pelo nome (JARVIS, EDITH, SEXTA-FEIRA, VISAO, PULSO, FAXINA, OFICINA, ESCUDO, GRANDE SABIO); ele responde falando. |
| `close_camera` | Closes the live camera view shown on screen. |
| `computer_control` | Controle de desktop por APIs normais: digitar, clicar, hotkeys, rolar, mover mouse e capturar tela. |
| `computer_settings` | Controls the computer: volume, play/pause/next/previous media, brightness, window management, keyboard shortcuts, typing text on screen, closing apps, fullscreen, dark mo... |
| `context_layout` | Detect or plan a lightweight desktop layout for programming, gaming, studying, or general use. |
| `desktop_control` | Controls the desktop: wallpaper, wallpaper_url, organize, clean, list, stats. |
| `evolution_manager` | Adaptação local supervisionada do Rafael. |
| `home_assistant` | Controls the optional local Home Assistant MQTT bridge. |
| `home_assistant_http` | Controls only allowlisted lights, switches, input booleans and media players through a private local Home Assistant HTTP URL. |
| `ias_stark` | Equipe de IAs auxiliares: JARVIS (coordena), EDITH (risco e decisão), SEXTA-FEIRA (prazos), VISAO (tela e câmera), PULSO (tempo de resposta), FAXINA (limpeza), OFICINA (m... |
| `identity_settings` | Changes the assistant or user's display name and persists it locally. |
| `idle_automations` | Opt-in, low-rate local automations that operate only while the Local Sentinel is active and the PC is idle. |
| `light_automations` | Automations lightweight and local for modest PCs: clipboard channels, thermal trend, advisory scrolling reminder, dry-run cleanup, orphan scan, fullscreen media focus and... |
| `local_operations_center` | Runs explicit, local and bounded checks for PC performance, network status, Sentinel alerts, focus state or OCR of a user-selected image. |
| `local_sentinel` | Opt-in local sentinel for low-rate defensive alerts about network changes, local listening ports, new processes, compatible temperature readings, sensitive clipboard chan... |
| `manage_monitor` | Add, remove, or list background monitoring topics. |
| `mente` | Ajusta como o Rafael pensa: modo (rapido/equilibrado/profundo), princípios permanentes e modelo. |
| `mobile_handoff` | Sincroniza o estado contextual entre Android e desktop por canal WebSocket autenticado. |
| `pc_audio` | Ouve o que está tocando no PC (vídeo, chamada, música) e transcreve offline. |
| `performance_profile` | Shows the automatically selected performance profile, local CPU/RAM snapshot, and conservative runtime limits. |
| `phone_control` | Age no celular Android conectado ao PC (adb): devices, status (bateria, tela), open_app (app = nome ou pacote; confirma se abriu), find_app, open_url (url), dial (number:... |
| `plugin_loader` | Carregador proativo leve. |
| `plugin_manager` | Lista plugins locais declarativos, informa plugins quebrados sem interromper Rafael e altera o estado persistente somente com confirmação. |
| `power_control` | Consulta, agenda ou cancela desligamento/reinicialização local. |
| `power_monitor` | Monitora bateria/UPS local e pode agendar desligamento não forçado. |
| `resource_monitor` | Monitor CPU and RAM with a single reading, short sample window, or opt-in voice alerts. |
| `resource_telemetry` | Consulta CPU, RAM, disco, temperatura disponível, latência e throughput observado de rede. |
| `screen_vision` | Vê a tela do PC localmente (offline). |
| `secure_leave` | Turns off displays when supported and locks the current OS session. |
| `security_guardian` | Guardião defensivo local: combina snapshot da rede, falhas de login e inicialização. |
| `security_sentinel` | Opt-in defensive local security tools. |
| `session_continuity` | Exporta ou importa um pacote local de continuidade com URLs, histórico recente do terminal e arquivos recentes. |
| `shutdown_rafael` | Shuts down the assistant completely. |
| `skill_manager` | Cria e executa skills locais declarativas. |
| `startup_monitor` | Compares Windows startup programs once a week or on demand. |
| `system_audio_capture` | Com confirmação explícita, capta o áudio reproduzido pelo Windows (chamadas, navegador, música, vídeos ou jogos) por WASAPI loopback ou Mixagem Estéreo e o mistura com o ... |
| `system_maintenance` | Performs safe, lightweight Windows maintenance diagnostics. |
| `system_status` | Returns real-time system metrics: CPU usage, RAM, GPU load, CPU temperature, uptime, and process count. |
| `usb_event_security` | Lista unidades removíveis e faz uma checagem defensiva após inserção. |
| `voice_rearm` | Rearma a escuta do Rafael sem mutar/desmutar o microfone físico. |
| `wifi_sensing` | Checks the real Wi-Fi sensing capability. |
| `windows_autopilot` | Automação do Windows com pywinauto e visão OpenCV. |
| `work_mode` | Enable, disable, restore or inspect lightweight reversible modes: work, ultra_focus, game and study. |

As habilidades da equipe de IAs (`ias_stark`, `chamar_agente`) e o maestro/esquadrões são descritas no README.
