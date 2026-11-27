"""Produtividade, planejamento e conhecimento pessoal.

Subconjunto de TOOL_DECLARATIONS do domínio "productivity_and_knowledge".
Gerado a partir de core/tool_catalog.py (v106) para permitir carregamento
por domínio e reduzir o catálogo monolítico enviado a cada sessão Gemini Live.
Não editar nomes de ferramentas aqui sem atualizar os dispatchers em main.py.
"""

TOOL_DECLARATIONS = [
    __import__('actions.escrever', fromlist=['DECLARATION']).DECLARATION,
    {'name': 'income_advisor',
     'description': 'Orienta de forma somente leitura sobre formas de gerar renda, YouTube, freelancing, '
                    'produtos digitais e investimentos. Usa uma base local leve; a pesquisa atual só é executada '
                    'quando solicitada explicitamente. Nunca promete lucro, executa ordens, transfere dinheiro '
                    'ou substitui um profissional. O aviso financeiro acompanha respostas de investimento.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'guide | guide_income | guide_investments | compare '
                                                             '| research | quiz_adaptive'},
                                   'mode': {'type': 'STRING',
                                            'description': 'Alias para action; income, investments ou '
                                                           'quiz_adaptive'},
                                   'topic': {'type': 'STRING',
                                             'description': 'Tema da dúvida, como YouTube, freelancing, renda '
                                                            'fixa, ações, cripto, FIIs ou imóveis'},
                                   'category': {'type': 'STRING', 'description': 'income ou investments'},
                                   'approach_a': {'type': 'STRING',
                                                  'description': 'Primeira opção no modo compare'},
                                   'approach_b': {'type': 'STRING',
                                                  'description': 'Segunda opção no modo compare'},
                                   'level': {'type': 'STRING',
                                             'description': 'iniciante | intermediário | avançado'},
                                   'answer': {'type': 'STRING',
                                              'description': 'Resposta do usuário para correção no quiz'},
                                   'progress': {'type': 'INTEGER',
                                                'description': 'Número da questão já respondida, de 0 a 20'}},
                    'required': []}},

    {'name': 'finance_info',
     'description': 'Provides read-only market information: stock/ETF/crypto quotes, historical snapshots and '
                    'local price alerts. Always state the as-of time and source. Never place trades, transfer '
                    'money, or present a quote as a guarantee.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'quote | crypto | add_alert | list_alerts | '
                                                             'check_alerts'},
                                   'symbol': {'type': 'STRING',
                                              'description': 'Ticker such as PETR4.SA, AAPL or BTC-USD'},
                                   'asset': {'type': 'STRING',
                                             'description': 'CoinGecko ID such as bitcoin or ethereum'},
                                   'currency': {'type': 'STRING', 'description': 'brl or usd'},
                                   'direction': {'type': 'STRING', 'description': 'above or below'},
                                   'target': {'type': 'NUMBER',
                                              'description': 'Price threshold for a local alert'},
                                   'period': {'type': 'STRING', 'description': '1d, 5d, 1mo, 3mo, 6mo or 1y'}},
                    'required': ['action']}},

    {'name': 'context_capsule',
     'description': 'Cápsula de contexto explícita e local para guardar objetivo, decisões, arquivos, pendências '
                    'e preferências de uma sessão. Não captura áudio, microfone, câmera ou tela; mascara '
                    'segredos; salvar e apagar são operações locais e apagar exige confirmed=true.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | preview | save | load | delete | purge'},
                                   'capsule_id': {'type': 'STRING', 'description': 'ID local da cápsula'},
                                   'objective': {'type': 'STRING', 'description': 'Objetivo da sessão'},
                                   'decisions': {'type': 'ARRAY',
                                                 'items': {'type': 'STRING'},
                                                 'description': 'Decisões tomadas'},
                                   'files': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Arquivos relevantes, sem enviar conteúdo'},
                                   'pending': {'type': 'ARRAY',
                                               'items': {'type': 'STRING'},
                                               'description': 'Pendências e perguntas abertas'},
                                   'preferences': {'type': 'OBJECT', 'description': 'Preferências da sessão'},
                                   'notes': {'type': 'STRING', 'description': 'Resumo local'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para apagar cápsulas'}},
                    'required': ['action']}},

    {'name': 'knowledge_vault',
     'description': 'Cofre de conhecimento local que indexa pastas autorizadas somente sob demanda, pesquisa por '
                    'relevância e suporta textos, código e PDF quando disponível. Não monitora pastas, não '
                    'executa arquivos, não envia conteúdo à internet e limpar o índice exige confirmed=true.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | add_root | remove_root | index | search | '
                                                             'clear'},
                                   'path': {'type': 'STRING', 'description': 'Pasta a autorizar ou remover'},
                                   'root': {'type': 'STRING',
                                            'description': 'Alias de path para pasta autorizada'},
                                   'roots': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Pastas explícitas para indexação pontual'},
                                   'query': {'type': 'STRING', 'description': 'Termos da pesquisa local'},
                                   'max_files': {'type': 'INTEGER',
                                                 'description': 'Limite da indexação, no máximo 500'},
                                   'limit': {'type': 'INTEGER',
                                             'description': 'Quantidade de resultados, no máximo 20'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para limpar o índice'}},
                    'required': ['action']}},

    {'name': 'daily_planner',
     'description': 'Planejador diário local e leve para tarefas, prioridades, sessões de foco/estudo e resumo '
                    'do dia. Não cria workers, timers ocultos ou notificações contínuas. Remoção de tarefas e '
                    'limpeza de histórico exigem confirmed=true; prepare_study_day é somente uma prévia.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | plan_day | daily_brief | add_task | '
                                                             'list_tasks | complete_task | remove_task | '
                                                             'start_session | session_note | end_session | '
                                                             'prepare_study_day | clear_history'},
                                   'title': {'type': 'STRING', 'description': 'Título da tarefa'},
                                   'task_id': {'type': 'STRING', 'description': 'ID da tarefa'},
                                   'goal': {'type': 'STRING', 'description': 'Objetivo do dia ou sessão'},
                                   'context': {'type': 'STRING',
                                               'description': 'general | study | work | game | personal'},
                                   'due': {'type': 'STRING',
                                           'description': 'Prazo YYYY-MM-DD ou YYYY-MM-DD HH:MM'},
                                   'priority': {'type': 'INTEGER', 'description': 'Prioridade de 1 a 5'},
                                   'duration_minutes': {'type': 'INTEGER',
                                                        'description': 'Duração estimada entre 5 e 480 minutos'},
                                   'notes': {'type': 'STRING', 'description': 'Observação local'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Necessário para remover tarefa ou limpar '
                                                                'histórico'}},
                    'required': ['action']}},

    {'name': 'study_coach',
     'description': 'Tutor de estudos local, com planos, materiais catalogados, flashcards, revisão espaçada, '
                    'quiz adaptativo e debate socrático. Não lê a tela, não grava o microfone e não envia '
                    'arquivos sozinho; read_material devolve o texto ao modelo, para criar cartões e perguntas. A avaliação aberta é orientativa e não substitui professor.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | create_plan | list_plans | add_material | '
                                                             'list_materials | add_card | list_cards | review | '
                                                             'rate_card (SM-2) | add_cards (lote, cards=[{front,back}]) | read_material (material_id ou path, offset) | session (cartões para estudar agora) | stats | quiz | answer | debate | schedule_review (marca revisão de uma atividade '
                                                             'em days dias às time, com lembrete do Windows)'},
                                   'topic': {'type': 'STRING', 'description': 'Tema de estudo'},
                                   'goal': {'type': 'STRING', 'description': 'Objetivo de aprendizagem'},
                                   'level': {'type': 'STRING',
                                             'description': 'iniciante | intermediário | avançado'},
                                   'days': {'type': 'INTEGER',
                                            'description': 'Duração do plano entre 1 e 365 dias'},
                                   'minutes_per_day': {'type': 'INTEGER',
                                                       'description': 'Minutos diários entre 10 e 240'},
                                   'path': {'type': 'STRING', 'description': 'Caminho local do material'},
                                   'text': {'type': 'STRING', 'description': 'Texto do material, se não houver arquivo (add_material)'},
                                   'cards': {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {'front': {'type': 'STRING'}, 'back': {'type': 'STRING'}}}, 'description': 'Cartões em lote (add_cards)'},
                                   'material_id': {'type': 'STRING', 'description': 'ID do material (read_material)'},
                                   'offset': {'type': 'INTEGER', 'description': 'Início da leitura (read_material)'},
                                   'front': {'type': 'STRING', 'description': 'Frente/pergunta do flashcard'},
                                   'back': {'type': 'STRING', 'description': 'Verso/resposta do flashcard'},
                                   'card_id': {'type': 'STRING', 'description': 'ID do flashcard'},
                                   'rating': {'type': 'INTEGER', 'description': 'Nota de memorização de 1 a 5'},
                                   'count': {'type': 'INTEGER', 'description': 'Número de questões entre 1 e 10'},
                                   'question': {'type': 'STRING', 'description': 'Pergunta ou ID para avaliação'},
                                   'answer': {'type': 'STRING', 'description': 'Resposta do usuário'},
                                   'time': {'type': 'STRING', 'description': 'Horário HH:MM da revisão (padrão 19:00)'}},
                    'required': ['action']}},

    {'name': 'project_organizer',
     'description': 'Analisa pastas (analyze: identifica o tipo, estrutura e problemas, só leitura), organiza '
                    'arquivos e projetos com inventário, espaço, duplicados, prévia por '
                    'extensão, criação de estrutura e backup ZIP. Ignora credenciais e segredos conhecidos, '
                    'limita varreduras e nunca move, cria ou apaga sem confirmação explícita.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | analyze | inbox_preview | space_report | duplicates '
                                                             '| organize_preview | organize | project_init | '
                                                             'backup_preview | backup'},
                                   'path': {'type': 'STRING',
                                            'description': 'Pasta local ou alias Downloads, Desktop, Documents '
                                                           'ou Home'},
                                   'root_path': {'type': 'STRING', 'description': 'Pasta-base para novo projeto'},
                                   'project_name': {'type': 'STRING', 'description': 'Nome seguro do projeto'},
                                   'output_path': {'type': 'STRING', 'description': 'Destino do backup ZIP'},
                                   'count': {'type': 'INTEGER',
                                             'description': 'Quantidade de maiores arquivos a listar'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Necessário para mover, criar projeto ou gerar '
                                                                'backup'}},
                    'required': ['action']}},

    {'name': 'academic_workspace',
     'description': 'Analisa PDFs, DOCX, CSV e Excel de materiais acadêmicos/IFB/SUAP, extrai conteúdo, '
                    'identifica indicadores numéricos, faltas, notas e estrutura de planilhas. Não envia dados '
                    'para terceiros.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'analyze | extract'},
                                   'file_path': {'type': 'STRING', 'description': 'Arquivo acadêmico local'},
                                   'path': {'type': 'STRING', 'description': 'Alias para file_path'}},
                    'required': []}},

    {'name': 'database_expert',
     'description': 'Especialista em bancos de dados: PostgreSQL, MySQL/MariaDB, SQLite, SQL Server, Oracle, '
                    'MongoDB, Redis, Cassandra, Elasticsearch e Neo4j. Modelagem, JOINs, CTEs, window functions, '
                    'índices, EXPLAIN, transações, pgAdmin e Power BI. Pode revisar SQL e gerar exemplos seguros.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'explain | generate | validate | review | transpile (converte SQL de dialect para target_dialect)'},
                                   'topic': {'type': 'STRING', 'description': 'Tema, pergunta ou SQL'},
                                   'question': {'type': 'STRING', 'description': 'Alias para topic'},
                                   'dialect': {'type': 'STRING', 'description': 'postgresql | mysql | sqlite | sqlserver | oracle | mongodb | redis | cassandra | elasticsearch | neo4j'},
                                   'kind': {'type': 'STRING', 'description': 'schema | upsert | index | join'},
                                   'table': {'type': 'STRING', 'description': 'Tabela alvo do exemplo'}, 'target_dialect': {'type': 'STRING', 'description': 'Dialeto de destino para transpile'},
                                   'secret_admirer': {'type': 'BOOLEAN',
                                                      'description': 'Opcional; adiciona um recado afetivo de '
                                                                     'admirador secreto'}},
                    'required': []}},

    {'name': 'route_planner',
     'description': 'Monta um trajeto e mostra um mapa flutuante do caminho. Quando GOOGLE_MAPS_API_KEY estiver '
                    'configurada, calcula também distância, tempo, trânsito e instruções passo a passo dentro da '
                    'HUD usando a Google Routes API; sem chave, mantém o mapa do Google Maps como fallback leve.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'origin': {'type': 'STRING',
                                              'description': 'Origem; deixe vazio para usar a localização atual '
                                                             'no Google Maps'},
                                   'destination': {'type': 'STRING', 'description': 'Destino'},
                                   'travelmode': {'type': 'STRING',
                                                  'description': 'driving | walking | bicycling | transit'},
                                   'waypoints': {'type': 'ARRAY',
                                                 'items': {'type': 'STRING'},
                                                 'description': 'Paradas intermediárias opcionais'},
                                   'open_browser': {'type': 'BOOLEAN',
                                                    'description': 'Abrir também no navegador padrão'}},
                    'required': ['destination']}},

    {'name': 'research_dossier',
     'description': 'Executa pesquisa profunda somente quando solicitada, reúne síntese, data de referência, '
                    'URLs identificadas, limitações e pode salvar um Markdown local. Não publica, não envia '
                    'arquivos pessoais e não mantém pesquisa contínua.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'research | create | save'},
                                   'query': {'type': 'STRING', 'description': 'Pergunta ou tema da pesquisa'},
                                   'topic': {'type': 'STRING', 'description': 'Alias para query'},
                                   'save': {'type': 'BOOLEAN',
                                            'description': 'Salvar o dossiê em Markdown na pasta local '
                                                           'memory/research_dossiers'}},
                    'required': ['action', 'query']}},

    *__import__('actions.agent_tools', fromlist=['DECLARATIONS']).DECLARATIONS,
    __import__('actions.daily_life', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.proactive_helper', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.work_toolkit', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.rotinas', fromlist=['DECLARATION']).DECLARATION,

    {'name': 'reminder',
     'description': 'Lembretes no Agendador do Windows com aviso na tela, voz e bipe. action=set (padrão) com '
                    'time HH:MM (+ date YYYY-MM-DD opcional) ou in_minutes; repeat daily | weekdays | weekly; '
                    'action=list mostra os agendados; action=cancel com id.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'set | list | cancel'},
                                   'date': {'type': 'STRING', 'description': 'Data YYYY-MM-DD (opcional; padrão hoje/amanhã)'},
                                   'time': {'type': 'STRING', 'description': 'Hora HH:MM (24h)'},
                                   'in_minutes': {'type': 'NUMBER', 'description': 'Daqui a quantos minutos'},
                                   'repeat': {'type': 'STRING', 'description': 'daily | weekdays | weekly (opcional)'},
                                   'message': {'type': 'STRING', 'description': 'Texto do lembrete'},
                                   'id': {'type': 'STRING', 'description': 'id do lembrete (action=cancel)'}},
                    'required': []}},

    {'name': 'research_report',
     'description': 'Pesquisa e produção de relatórios locais. Pode fazer pesquisa profunda com busca web, '
                    'consolidar fontes e URLs, salvar Markdown e, quando reportlab estiver instalado, gerar um '
                    'PDF com o conteúdo relacionado. Não publica nem envia arquivos automaticamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'research | deep_research | create'},
                                   'title': {'type': 'STRING', 'description': 'Título do relatório'},
                                   'topic': {'type': 'STRING', 'description': 'Tema do relatório'},
                                   'query': {'type': 'STRING', 'description': 'Consulta para pesquisa profunda'},
                                   'content': {'type': 'STRING',
                                               'description': 'Conteúdo já reunido para o relatório'},
                                   'source_urls': {'type': 'ARRAY',
                                                   'items': {'type': 'STRING'},
                                                   'description': 'Links/fonte extras'},
                                   'research': {'type': 'BOOLEAN',
                                                'description': 'Executa pesquisa web antes de criar o relatório'},
                                   'pdf': {'type': 'BOOLEAN',
                                           'description': 'Gera também PDF quando o suporte opcional estiver '
                                                          'instalado'}},
                    'required': []}},

    {'name': 'quick_notepad',
     'description': 'Abre ou fecha o bloco de notas rápido flutuante do Rafael. O conteúdo é salvo localmente em '
                    'memory/notes/quick_notes.txt; não executa nem interpreta o texto.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'open | append | close'},
                                   'text': {'type': 'STRING',
                                            'description': 'Texto opcional para acrescentar à nota; limite '
                                                           'prático de 2000 caracteres por comando'}},
                    'required': ['action']}},

    {'name': 'flight_finder',
     'description': 'Searches Google Flights and speaks the best options.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'origin': {'type': 'STRING', 'description': 'Departure city or airport code'},
                                   'destination': {'type': 'STRING',
                                                   'description': 'Arrival city or airport code'},
                                   'date': {'type': 'STRING', 'description': 'Departure date (any format)'},
                                   'return_date': {'type': 'STRING',
                                                   'description': 'Return date for round trips'},
                                   'passengers': {'type': 'INTEGER',
                                                  'description': 'Number of passengers (default: 1)'},
                                   'cabin': {'type': 'STRING',
                                             'description': 'economy | premium | business | first'},
                                   'save': {'type': 'BOOLEAN', 'description': 'Save results to Notepad'}},
                    'required': ['origin', 'destination', 'date']}},

    {'name': 'live_context',
     'description': 'Mantém contexto visual local e temporário para aulas/PDFs. Captura somente após opt-in, não '
                    'envia a tela para a internet e apaga o arquivo ao parar.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | start | stop | capture | note'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação para ativar o contexto'},
                                   'note': {'type': 'STRING',
                                            'description': 'Observação opcional sobre o conteúdo'}},
                    'required': ['action']}},

    {'name': 'speech_coach',
     'description': 'Analisa uma transcrição fornecida pelo usuário e conta vícios de linguagem. Não grava '
                    'reuniões automaticamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | start | analyze'},
                                   'transcript': {'type': 'STRING',
                                                  'description': 'Transcrição local autorizada'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação para análise de gravação local'}},
                    'required': ['action']}},

    {'name': 'debate_simulator',
     'description': 'Estrutura uma crítica adversarial equilibrada de uma ideia, com hipóteses, riscos, '
                    'contra-argumentos e experimento de validação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | analyze | critique'},
                                   'idea': {'type': 'STRING', 'description': 'Ideia ou projeto a criticar'},
                                   'context': {'type': 'STRING', 'description': 'Contexto adicional'}},
                    'required': ['action']}},

    {'name': 'decision_matrix',
     'description': 'Compara de 2 a 8 opções localmente por média ponderada. Organiza critérios, pesos de 1 a 5 '
                    'e notas de 0 a 10; não compra, vende, recomenda investimento ou toma decisões pelo usuário.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | analyze | compare'},
                                   'options': {'type': 'ARRAY',
                                               'items': {'type': 'STRING'},
                                               'description': 'Duas a oito opções distintas'},
                                   'criteria': {'type': 'ARRAY',
                                                'items': {'type': 'OBJECT'},
                                                'description': 'Itens com name, weight de 1 a 5 e scores por '
                                                               'opção de 0 a 10'}},
                    'required': ['options', 'criteria']}},

    {'name': 'first_principles_decon',
     'description': 'Decompõe uma meta em fatos, suposições, restrições, perguntas fundamentais e microtarefas '
                    'reversíveis. A prévia não altera dados; salvar o plano local requer confirmação explícita.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | analyze | preview | decompose | save'},
                                   'problem': {'type': 'STRING', 'description': 'Problema ou meta a decompor'},
                                   'goal': {'type': 'STRING', 'description': 'Resultado observável desejado'},
                                   'constraints': {'type': 'STRING',
                                                   'description': 'Limites de tempo, orçamento, privacidade ou '
                                                                  'recursos'},
                                   'plan_name': {'type': 'STRING',
                                                 'description': 'Nome local opcional para um plano salvo'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita necessária somente para '
                                                                'save'}},
                    'required': ['action', 'problem']}},

    {'name': 'save_memory',
     'description': 'Save an important personal fact about the user to long-term memory. Call this silently '
                    'whenever the user reveals something worth remembering: name, age, city, job, preferences, '
                    'hobbies, relationships, projects, or future plans. Do NOT call for: weather, reminders, '
                    'searches, or one-time commands. Do NOT announce that you are saving — just call it '
                    'silently. Values must be in English regardless of the conversation language.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'category': {'type': 'STRING',
                                                'description': 'identity — name, age, birthday, city, job, '
                                                               'language, nationality | preferences — favorite '
                                                               'food/color/music/film/game/sport, hobbies | '
                                                               'projects — active projects, goals, things being '
                                                               'built | relationships — friends, family, '
                                                               'partner, colleagues | wishes — future plans, '
                                                               'things to buy, travel dreams | notes — habits, '
                                                               'schedule, anything else worth remembering'},
                                   'key': {'type': 'STRING',
                                           'description': 'Short snake_case key (e.g. name, favorite_food, '
                                                          'sister_name)'},
                                   'value': {'type': 'STRING',
                                             'description': 'Concise value in English (e.g. Fatih, pizza, older '
                                                            'sister)'}},
                    'required': ['category', 'key', 'value']}},
]
