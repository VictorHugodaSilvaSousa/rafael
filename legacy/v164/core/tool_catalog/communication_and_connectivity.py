"""Comunicação, mensageria e conectividade externa.

Subconjunto de TOOL_DECLARATIONS do domínio "communication_and_connectivity".
Gerado a partir de core/tool_catalog.py (v106) para permitir carregamento
por domínio e reduzir o catálogo monolítico enviado a cada sessão Gemini Live.
Não editar nomes de ferramentas aqui sem atualizar os dispatchers em main.py.
"""

TOOL_DECLARATIONS = [

    {'name': 'intelligent_recorder',
     'description': 'Gravação inteligente local: captura tela, microfone e áudio do computador separadamente e, ao finalizar, gera MP4 quando ffmpeg estiver disponível e um relatório com trechos candidatos a destaque usando atividade de áudio e mudanças visuais. Não envia o vídeo para a nuvem automaticamente. Iniciar exige confirmação explícita.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | start | stop | analyze'},
                                   'name': {'type': 'STRING', 'description': 'Nome opcional da gravação'},
                                   'duration_seconds': {'type': 'NUMBER', 'description': 'Duração opcional; 0 = até parar'},
                                   'fps': {'type': 'INTEGER', 'description': 'FPS entre 5 e 20; padrão 10'},
                                   'width': {'type': 'INTEGER', 'description': 'Largura máxima; padrão 1280'},
                                   'height': {'type': 'INTEGER', 'description': 'Altura máxima; padrão 720'},
                                   'path': {'type': 'STRING', 'description': 'Caminho de uma gravação para análise'},
                                   'confirmed': {'type': 'BOOLEAN', 'description': 'Obrigatório para iniciar a gravação'}},
                    'required': ['action']}},

    {'name': 'background_mode',
     'description': 'Ativa ou desativa o modo segundo plano de baixo consumo do Rafael. Oculta a HUD e pausa atualizações visuais contínuas, preservando áudio, microfone e sessão. Use para deixar o Rafael ativo em segundo plano sem manter renderização desnecessária.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | on | off | toggle'}},
                    'required': ['action']}},
    {'name': 'nead_student_monitor',
     'description': 'Monitora o NEAD IFB (Moodle) usando Web Services quando configurados e, como fallback, um perfil de navegador persistente autenticado pelo usuário. Analisa somente cursos, alunos, atividades, progresso e registros de acesso que a conta de mediador realmente consiga visualizar. Não altera áudio/microfone e não armazena senha.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | setup | scan | report | history | configure_daily'},
                                   'time': {'type': 'STRING', 'description': 'Horário diário HH:MM para configure_daily; padrão 07:00'},
                                   'wait_seconds': {'type': 'INTEGER', 'description': 'Tempo máximo para concluir o login inicial no setup'},
                                   'limit': {'type': 'INTEGER', 'description': 'Quantidade de registros de histórico'},
                                   'register_os_task': {'type': 'BOOLEAN', 'description': 'Registra o agendamento diário no Windows; padrão true'}},
                    'required': ['action']}},
    {'name': 'site_change_monitor',
     'description': 'Monitora a página pública do IFB Campus Brasília e detecta novas publicações. Use para configurar, iniciar, parar, consultar status ou verificar agora. O alvo padrão é https://www.ifb.edu.br/brasilia; não usa login, cookies ou automação de formulários. A ativação contínua exige confirmed=true.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | check | configure | start | stop'},
                                   'interval_minutes': {'type': 'NUMBER', 'description': 'Intervalo entre verificações; mínimo 5 minutos; padrão 60'},
                                   'confirmed': {'type': 'BOOLEAN', 'description': 'Obrigatório para configure/start'}},
                    'required': ['action']}},
    {'name': 'rafael_command_center',
     'description': 'Mostra e organiza as habilidades locais do Rafael em pacotes: Central do PC, Proteção, '
                    'Produtividade, Estudo e criação, Celular e casa, e Evolução supervisionada. É somente '
                    'leitura e planejamento: não ativa workers, não envia dados, não abre apps e não altera '
                    'áudio ou microfone. Use para apresentar poderes, consultar comandos ou recomendar um '
                    'conjunto seguro de ferramentas para um objetivo.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'overview | diagnostic | brief | creation_path | '
                                                             'preflight | connection_plan | pack | recommend | '
                                                             'commands | privacy'},
                                   'pack': {'type': 'STRING',
                                            'description': 'central_pc | protecao | produtividade | '
                                                           'estudo_criacao | celular_casa | evolucao'},
                                   'goal': {'type': 'STRING',
                                            'description': 'Objetivo em linguagem natural para receber '
                                                           'recomendação ou checagem de confirmação, sem '
                                                           'executar ações'},
                                   'route': {'type': 'STRING',
                                             'description': 'estudo | programacao | jogo | aplicativo | '
                                                            'conteudo, para um roteiro de criação em prévia'},
                                   'target': {'type': 'STRING',
                                              'description': 'rafael_wake | casa | continuidade, para um plano '
                                                             'de conexão local em prévia'}},
                    'required': []}},

    {'name': 'email_digest',
     'description': 'Reads only the subjects of recent unread emails through configured IMAP in read-only mode; '
                    'never marks messages read or reads bodies.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'max_items': {'type': 'INTEGER',
                                                 'description': 'Maximum number of subjects, 1 to 30'}},
                    'required': []}},

    {'name': 'morning_mode',
     'description': 'Opens configured work tabs and prepares a lightweight morning brief with local calendar '
                    'commitments, unread email subjects, and a weather query. Never invents weather or executes '
                    'downloaded files.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'open_tabs': {'type': 'BOOLEAN', 'description': 'Open configured work URLs'},
                                   'include_email': {'type': 'BOOLEAN',
                                                     'description': 'Include unread email subjects'},
                                   'city': {'type': 'STRING',
                                            'description': 'Optional city for the weather query'}},
                    'required': []}},

    {'name': 'mobile_companion',
     'description': 'Controls the optional Android-to-PC bridge. It is disabled by default, can bind only to a '
                    'user-provided private IPv4 and exposes only status, performance, network, alerts and '
                    'privacy queries. Pairing, start, stop and revoke require explicit confirmation; it never '
                    'exposes a public endpoint or mutable PC actions.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | prepare | start | qr | test | stop | '
                                                             'revoke'},
                                   'host': {'type': 'STRING',
                                            'description': 'Private IPv4 of this PC for the local Wi-Fi bridge, '
                                                           'such as 192.168.1.20; required for start'},
                                   'port': {'type': 'INTEGER',
                                            'description': 'Local private-network port from 1024 to 65535; '
                                                           'default 8791'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Required for prepare, start, stop and revoke'}},
                    'required': ['action']}},

    {'name': 'connected_assistance',
     'description': 'Prepares safe previews for web research, HTTPS forms, meeting notes and email drafts. It '
                    'never reads remote accounts, fills or submits forms, creates remote events or sends '
                    'messages. Opening a page or saving a local ICS/EML draft requires confirmed=true.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | browse_preview | open_search | '
                                                             'form_preview | open_form | meeting_preview | '
                                                             'meeting_save | email_preview | email_save | '
                                                             'email_send'},
                                   'query': {'type': 'STRING',
                                             'description': 'Search terms for a local preview or explicitly '
                                                            'confirmed browser opening'},
                                   'provider': {'type': 'STRING', 'description': 'google | duckduckgo | youtube'},
                                   'url': {'type': 'STRING',
                                           'description': 'HTTPS form URL for preview or explicitly confirmed '
                                                          'opening'},
                                   'fields': {'type': 'OBJECT',
                                              'description': 'Proposed form fields; sensitive names are masked '
                                                             'and never typed'},
                                   'topic': {'type': 'STRING',
                                             'description': 'Meeting title for a local agenda or ICS draft'},
                                   'attendees': {'type': 'ARRAY',
                                                 'items': {'type': 'STRING'},
                                                 'description': 'Names or addresses for a draft only; no '
                                                                'invitation is sent'},
                                   'duration_minutes': {'type': 'INTEGER',
                                                        'description': 'Meeting duration from 15 to 180 minutes'},
                                   'recipients': {'type': 'ARRAY',
                                                  'items': {'type': 'STRING'},
                                                  'description': 'Recipients for an EML draft only; no email is '
                                                                 'sent'},
                                   'subject': {'type': 'STRING', 'description': 'Draft email subject'},
                                   'body': {'type': 'STRING', 'description': 'Draft email body'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Required before opening a page or saving a '
                                                                'local ICS/EML draft'}},
                    'required': ['action']}},

    {'name': 'open_app',
     'description': 'Opens any application on the computer. Use this whenever the user asks to open, launch, or '
                    'start any app, website, or program. Always call this tool — never just say you opened it.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'app_name': {'type': 'STRING',
                                                'description': "Exact name of the application (e.g. 'WhatsApp', "
                                                               "'Chrome', 'Spotify')"}},
                    'required': ['app_name']}},

    {'name': 'web_search',
     'description': 'Searches the web. Use for ANY question about current facts, events, prices, or topics — '
                    "always prefer this over guessing. Modes: 'search' (default), 'news' (latest headlines on a "
                    "topic), 'research' (deep comprehensive answer), 'images' (image metadata and links), "
                    "'price' (product cost lookup), 'compare' (side-by-side comparison of items), 'read' (query = a full URL; extracts the page's main text, e.g. documentation). If a provider "
                    'returns no results, the search action uses a read-only fallback and must report when '
                    'results are unavailable; never invent sources.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'query': {'type': 'STRING', 'description': 'Search query or topic'},
                                   'mode': {'type': 'STRING',
                                            'description': 'search | news | research | images | price | compare | read'},
                                   'items': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Items to compare (compare mode)'},
                                   'aspect': {'type': 'STRING',
                                              'description': 'Comparison aspect: price | specs | reviews | '
                                                             'features'}},
                    'required': ['query']}},

    {'name': 'weather_report',
     'description': 'Gives the weather report to user',
     'parameters': {'type': 'OBJECT',
                    'properties': {'city': {'type': 'STRING', 'description': 'City name'}},
                    'required': ['city']}},

    {'name': 'send_message',
     'description': 'Sends a text message via WhatsApp, Telegram, or other messaging platform.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'receiver': {'type': 'STRING', 'description': 'Recipient contact name'},
                                   'message_text': {'type': 'STRING', 'description': 'The message to send'},
                                   'platform': {'type': 'STRING',
                                                'description': 'Platform: WhatsApp, Telegram, etc.'}},
                    'required': ['receiver', 'message_text', 'platform']}},

    {'name': 'conversation_delegate',
     'description': 'Gerencia conversas delegadas de forma controlada. Prepara respostas, mantém histórico local '
                    'e pode enviar por plataformas já suportadas somente após confirmação. A sessão deve '
                    'divulgar que é uma IA; não simula identidade humana. O usuário define destinatário, '
                    'objetivo e limites.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'start | status | draft | reply | send | stop'},
                                   'receiver': {'type': 'STRING', 'description': 'Contato destinatário'},
                                   'platform': {'type': 'STRING',
                                                'description': 'WhatsApp, Telegram, Signal, Discord, Messenger '
                                                               'ou Instagram'},
                                   'incoming': {'type': 'STRING',
                                                'description': 'Mensagem recebida para gerar a próxima resposta'},
                                   'goal': {'type': 'STRING', 'description': 'Objetivo limitado da conversa'},
                                   'tone': {'type': 'STRING', 'description': 'Tom da conversa'},
                                   'message_text': {'type': 'STRING',
                                                    'description': 'Mensagem pronta para envio'},
                                   'disclose_ai': {'type': 'BOOLEAN',
                                                   'description': 'Mantém a identificação de que o interlocutor '
                                                                  'é uma IA; padrão true'},
                                   'max_turns': {'type': 'INTEGER',
                                                 'description': 'Máximo de turnos automáticos, 1 a 20'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Necessário para iniciar, enviar ou encerrar'}},
                    'required': ['action']}},

    {'name': 'browser_control',
     'description': 'Controls any web browser. Use for: opening websites, searching the web, clicking elements, '
                    'filling forms, scrolling, screenshots, navigation, any web-based task. Simple open/search '
                    "requests launch the user's own browser normally (their real profile and logged-in "
                    'accounts); interactive actions (click, type, fill_form...) attach an automation browser. '
                    "Always pass the 'browser' parameter when the user specifies a browser (e.g. 'open in Edge', "
                    "'use Firefox', 'open Chrome'). Multiple browsers can run simultaneously.",
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'go_to | search | click | type | scroll | fill_form '
                                                             '| smart_click | smart_type | get_text | get_url | '
                                                             'press | new_tab | close_tab | screenshot | back | '
                                                             'forward | reload | switch | list_browsers | close '
                                                             '| close_all'},
                                   'browser': {'type': 'STRING',
                                               'description': 'Target browser: chrome | edge | firefox | opera | '
                                                              'operagx | brave | vivaldi | safari. Omit to use '
                                                              'the currently active browser.'},
                                   'url': {'type': 'STRING', 'description': 'URL for go_to / new_tab action'},
                                   'query': {'type': 'STRING', 'description': 'Search query for search action'},
                                   'engine': {'type': 'STRING',
                                              'description': 'Search engine: google | bing | duckduckgo | yandex '
                                                             '(default: google)'},
                                   'selector': {'type': 'STRING', 'description': 'CSS selector for click/type'},
                                   'text': {'type': 'STRING', 'description': 'Text to click or type'},
                                   'description': {'type': 'STRING',
                                                   'description': 'Element description for '
                                                                  'smart_click/smart_type'},
                                   'direction': {'type': 'STRING', 'description': 'up | down for scroll'},
                                   'amount': {'type': 'INTEGER',
                                              'description': 'Scroll amount in pixels (default: 500)'},
                                   'key': {'type': 'STRING',
                                           'description': 'Key name for press action (e.g. Enter, Escape, F5)'},
                                   'path': {'type': 'STRING', 'description': 'Save path for screenshot'},
                                   'incognito': {'type': 'BOOLEAN',
                                                 'description': 'Open in private/incognito mode'},
                                   'clear_first': {'type': 'BOOLEAN',
                                                   'description': 'Clear field before typing (default: true)'}},
                    'required': ['action']}},

    {'name': 'quick_search',
     'description': 'Abre uma pesquisa direta no navegador padrão. Use Google para pesquisas gerais e YouTube '
                    'para vídeos/músicas. Não envia dados para outros serviços além do site escolhido.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'target': {'type': 'STRING', 'description': 'google ou youtube'},
                                   'query': {'type': 'STRING', 'description': 'Texto da pesquisa'}},
                    'required': ['target', 'query']}},

    {'name': 'delivery_tracker',
     'description': 'Salva e consulta códigos de rastreio. Usa a API oficial somente se configurada com '
                    'credenciais autorizadas; caso contrário prepara o link oficial e não faz scraping.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'list | add | remove | check | start | stop'},
                                   'code': {'type': 'STRING', 'description': 'Código de rastreio dos Correios'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação para salvar, remover ou iniciar '
                                                                'consultas'}},
                    'required': ['action']}},
]
