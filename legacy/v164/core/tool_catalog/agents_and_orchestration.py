"""Agentes multi-skill e orquestração.

Subconjunto de TOOL_DECLARATIONS do domínio "agents_and_orchestration".
Gerado a partir de core/tool_catalog.py (v106) para permitir carregamento
por domínio e reduzir o catálogo monolítico enviado a cada sessão Gemini Live.
Não editar nomes de ferramentas aqui sem atualizar os dispatchers em main.py.
"""

TOOL_DECLARATIONS = [
    {'name': 'rafael_engine_v2',
     'description': 'Motor operacional v2 do Rafael. Reúne confiabilidade, recuperação, gateway local de voz, '
                    'prioridade de áudio, contexto unificado, memória de projeto, indexação incremental, grafo '
                    'de código, regressão, patches seguros, pipeline universal de arquivos, inteligência '
                    'acadêmica, linhagem, confiança, roteamento de modelos, failover, aprendizado adaptativo, '
                    'otimização de ferramentas, composição/testes/sandbox de skills, permissões, '
                    'observabilidade, incidentes, snapshots e QA de documentos. Operações de escrita exigem '
                    'confirmação quando indicado; não executa shell arbitrário.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'capabilities | voice | priority | context | '
                                                             'project_brain | index | code_graph | regression | '
                                                             'patch | file | academic | lineage | confidence | '
                                                             'model_route | failover | learning | optimizer | '
                                                             'compose | skill_tests | sandbox | permissions | '
                                                             'observability | incident | snapshot | qa | batch | '
                                                             'heal | verify'},
                                   'sub_action': {'type': 'STRING',
                                                  'description': 'Ação secundária conforme a operação'},
                                   'text': {'type': 'STRING', 'description': 'Texto para gateway de voz'},
                                   'load': {'type': 'NUMBER', 'description': 'Carga de CPU/RAM'},
                                   'voice_active': {'type': 'BOOLEAN', 'description': 'Se a voz está ativa'},
                                   'extra': {'type': 'OBJECT', 'description': 'Contexto adicional'},
                                   'project_dir': {'type': 'STRING', 'description': 'Diretório do projeto'},
                                   'max_files': {'type': 'INTEGER',
                                                 'description': 'Máximo de arquivos indexados'},
                                   'symbol': {'type': 'STRING', 'description': 'Símbolo para busca no grafo'},
                                   'command': {'type': 'STRING', 'description': 'compileall ou pytest'},
                                   'path': {'type': 'STRING', 'description': 'Arquivo alvo'},
                                   'content': {'type': 'STRING', 'description': 'Conteúdo para patch'},
                                   'confirmed': {'type': 'BOOLEAN', 'description': 'Confirmação para escrita'},
                                   'dataset': {'type': 'STRING', 'description': 'Nome do conjunto'},
                                   'source': {'type': 'STRING', 'description': 'Fonte dos dados'},
                                   'fields': {'type': 'ARRAY',
                                              'items': {'type': 'STRING'},
                                              'description': 'Campos rastreados'},
                                   'value': {'type': 'STRING', 'description': 'Valor a avaliar'},
                                   'evidence': {'type': 'INTEGER', 'description': 'Quantidade de evidências'},
                                   'conflicts': {'type': 'INTEGER', 'description': 'Quantidade de conflitos'},
                                   'completeness': {'type': 'NUMBER', 'description': 'Completude entre 0 e 1'},
                                   'task': {'type': 'STRING', 'description': 'Tarefa para roteamento/otimização'},
                                   'provider': {'type': 'STRING', 'description': 'Provedor de modelo'},
                                   'strategy': {'type': 'STRING', 'description': 'Estratégia de execução'},
                                   'outcome': {'type': 'NUMBER',
                                               'description': 'Resultado/recompensa entre -1 e 1'},
                                   'name': {'type': 'STRING', 'description': 'Nome da skill composta'},
                                   'skills': {'type': 'ARRAY',
                                              'items': {'type': 'STRING'},
                                              'description': 'Skills componentes'},
                                   'skill': {'type': 'STRING', 'description': 'Nome da skill'},
                                   'capability': {'type': 'STRING', 'description': 'Capacidade sob política'},
                                   'permission': {'type': 'STRING', 'description': 'Permissão'},
                                   'component': {'type': 'STRING', 'description': 'Componente'},
                                   'error': {'type': 'STRING', 'description': 'Erro/incidente'},
                                   'context': {'type': 'STRING', 'description': 'Contexto textual'},
                                   'question': {'type': 'STRING', 'description': 'Pergunta documental'},
                                   'operation': {'type': 'STRING', 'description': 'Operação verificada'},
                                   'result': {'type': 'STRING', 'description': 'Resultado da operação'},
                                   'expected': {'type': 'STRING', 'description': 'Resultado esperado'},
                                   'paths': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Arquivos para processamento em lote'}},
                    'required': ['action']}},

    {'name': 'super_agent',
     'description': 'Cérebro de tarefas do Rafael: planeja tarefas compostas, cria dependências, executa etapas '
                    'de análise em paralelo com limite adaptativo, valida resultados, mantém estado e memória '
                    'local e oferece recuperação segura. Não executa shell arbitrário; ações destrutivas ou de '
                    'escrita permanecem protegidas.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'super_agent'},
                                   'super_action': {'type': 'STRING',
                                                    'description': 'capabilities | plan | execute | status | '
                                                                   'health | recover | remember | recall | '
                                                                   'resource_policy'},
                                   'goal': {'type': 'STRING', 'description': 'Objetivo completo da tarefa'},
                                   'task_id': {'type': 'STRING',
                                               'description': 'ID de tarefa retornado por plan'},
                                   'key': {'type': 'STRING', 'description': 'Chave curta para memória local'},
                                   'value': {'type': 'STRING',
                                             'description': 'Valor a armazenar na memória local'},
                                   'reason': {'type': 'STRING', 'description': 'Motivo da recuperação segura'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirma recuperação que altera estado '
                                                                'transitório'}},
                    'required': ['action']}},

    {'name': 'agent_orchestrator',
     'description': 'Orquestrador modular para combinar as novas capacidades do Rafael: fusão de contexto, '
                    'planejamento de tarefas, roteamento de intenção, estado persistente, inteligência universal '
                    'de arquivos, análise acadêmica, qualidade de dados, indexação de projetos, diagnóstico e '
                    'refatoração segura, testes limitados, dependências, automação de desktop, pesquisa, '
                    'relatórios, dados/Power BI/SQL, fila em segundo plano, política de recursos, rollback, '
                    'auditoria e modo seguro. Não executa shell arbitrário; testes e Git são limitados a '
                    'operações permitidas, e commit/rollback exigem confirmação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'capabilities | plan | context | index_project | '
                                                             'diagnose_bug | refactor_plan | test | git | '
                                                             'rollback | resource_policy | parallel | graph | '
                                                             'reinforcement_feedback | reinforcement_select | '
                                                             'reinforcement_status | reinforcement_reset'},
                                   'goal': {'type': 'STRING', 'description': 'Objetivo da tarefa'},
                                   'project_dir': {'type': 'STRING', 'description': 'Diretório do projeto'},
                                   'error': {'type': 'STRING', 'description': 'Traceback/erro para diagnóstico'},
                                   'files': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Arquivos alvo de uma refatoração'},
                                   'command': {'type': 'STRING', 'description': 'compileall ou pytest'},
                                   'cwd': {'type': 'STRING', 'description': 'Diretório de execução'},
                                   'git_action': {'type': 'STRING', 'description': 'status | diff | commit'},
                                   'message': {'type': 'STRING', 'description': 'Mensagem de commit'},
                                   'path': {'type': 'STRING', 'description': 'Arquivo para rollback'},
                                   'cpu': {'type': 'NUMBER', 'description': 'Uso de CPU em porcentagem'},
                                   'memory': {'type': 'NUMBER', 'description': 'Uso de memória em porcentagem'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirma operações de escrita/commit/rollback'},
                                   'tasks': {'type': 'ARRAY',
                                             'items': {'type': 'OBJECT'},
                                             'description': 'Tarefas independentes para action=parallel. Cada '
                                                            'uma: id, action e params.'},
                                   'nodes': {'type': 'ARRAY',
                                             'items': {'type': 'OBJECT'},
                                             'description': 'Grafo DAG para action=graph. Cada nó: id, action, '
                                                            'params e depends_on.'},
                                   'max_workers': {'type': 'INTEGER',
                                                   'description': 'Limite solicitado de workers; o Rafael reduz '
                                                                  'automaticamente conforme CPU/RAM.'},
                                   'strategy': {'type': 'STRING',
                                                'description': 'Nome da estratégia local a receber feedback.'},
                                   'reward': {'type': 'NUMBER',
                                              'description': 'Recompensa entre -1 e 1; positivo melhora a '
                                                             'prioridade, negativo reduz.'},
                                   'context': {'type': 'STRING',
                                               'description': 'Contexto curto da tarefa para auditoria do '
                                                              'aprendizado.'},
                                   'actions': {'type': 'ARRAY',
                                               'items': {'type': 'STRING'},
                                               'description': 'Estratégias candidatas para selecionar.'}},
                    'required': ['action']}},
]
