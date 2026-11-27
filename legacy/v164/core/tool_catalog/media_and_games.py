"""Mídia, criação visual, jogos e reconhecimento facial/tela.

Subconjunto de TOOL_DECLARATIONS do domínio "media_and_games".
Gerado a partir de core/tool_catalog.py (v106) para permitir carregamento
por domínio e reduzir o catálogo monolítico enviado a cada sessão Gemini Live.
Não editar nomes de ferramentas aqui sem atualizar os dispatchers em main.py.
"""

TOOL_DECLARATIONS = [
    {'name': 'media_tools',
     'description': 'Analisa imagens e vídeos locais com metadados e amostragem leve; cria miniaturas, quadros, '
                    'imagens conceituais e vídeos MP4/AVI a partir de imagens usando processamento local. As '
                    'ações create_image/create_video não enviam arquivos ou prompts para a rede, não executam '
                    'código e não sobrescrevem arquivos sem confirmed=true. Geração fotorrealista por IA exige '
                    'um provedor externo configurado separadamente e não é ativada implicitamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'analyze | thumbnail | frame | create_image | '
                                                             'create_video'},
                                   'path': {'type': 'STRING',
                                            'description': 'Caminho local de imagem ou vídeo para '
                                                           'analyze/thumbnail/frame'},
                                   'image_paths': {'type': 'ARRAY',
                                                   'items': {'type': 'STRING'},
                                                   'description': 'Imagens locais para montar o vídeo; vazio usa '
                                                                  'uma arte local gerada pelo prompt'},
                                   'prompt': {'type': 'STRING',
                                              'description': 'Descrição da imagem ou vídeo; texto limitado e '
                                                             'processado localmente'},
                                   'output_path': {'type': 'STRING',
                                                   'description': 'Saída .png/.jpg/.webp para imagem ou '
                                                                  '.mp4/.avi/.mov para vídeo'},
                                   'title': {'type': 'STRING', 'description': 'Título opcional na arte local'},
                                   'subtitle': {'type': 'STRING',
                                                'description': 'Subtítulo opcional na arte local'},
                                   'width': {'type': 'INTEGER',
                                             'description': 'Largura limitada pelo perfil Lite'},
                                   'height': {'type': 'INTEGER',
                                              'description': 'Altura limitada pelo perfil Lite'},
                                   'seconds': {'type': 'NUMBER',
                                               'description': 'Duração do vídeo entre 1 e 60 segundos'},
                                   'fps': {'type': 'INTEGER', 'description': 'Quadros por segundo entre 6 e 24'},
                                   'second': {'type': 'NUMBER',
                                              'description': 'Posição do vídeo em segundos para extração de '
                                                             'quadro'},
                                   'overwrite': {'type': 'BOOLEAN',
                                                 'description': 'Permite substituir arquivo existente somente '
                                                                'com confirmação explícita'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Confirmação explícita para sobrescrever arquivo '
                                                                'existente'}},
                    'required': ['action']}},

    {'name': 'content_creator',
     'description': 'Cria localmente pacotes de conteúdo para TikTok, YouTube e Shorts com títulos, descrição, '
                    'legenda, hashtags, gancho, roteiro, CTA e checklist de revisão. Usa o LLM local configurado '
                    'quando disponível e possui fallback determinístico leve. Não publica, não promete '
                    'viralização ou renda, não compra engajamento e exige revisão humana.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'generate | package | metadata | script | '
                                                             'checklist'},
                                   'topic': {'type': 'STRING',
                                             'description': 'Tema do vídeo, limitado e sem dados sensíveis '
                                                            'desnecessários'},
                                   'platform': {'type': 'STRING',
                                                'description': 'tiktok | youtube | youtube_shorts'},
                                   'audience': {'type': 'STRING', 'description': 'Público-alvo opcional'},
                                   'tone': {'type': 'STRING',
                                            'description': 'Tom: direto, educativo, descontraído ou técnico'},
                                   'content_type': {'type': 'STRING',
                                                    'description': 'educativo, entretenimento, tutorial, review '
                                                                   'ou história'},
                                   'duration_seconds': {'type': 'INTEGER',
                                                        'description': 'Duração aproximada entre 1 e 3600 '
                                                                       'segundos'},
                                   'include_cta': {'type': 'BOOLEAN',
                                                   'description': 'Incluir chamada para comentário, salvamento '
                                                                  'ou inscrição'},
                                   'synthetic': {'type': 'BOOLEAN',
                                                 'description': 'Indica que o vídeo usa conteúdo gerado ou '
                                                                'alterado por IA'},
                                   'use_local_llm': {'type': 'BOOLEAN',
                                                     'description': 'Usar o backend local configurado; false usa '
                                                                    'apenas fallback local'}},
                    'required': ['action', 'topic']}},

    {'name': 'game_workspace',
     'description': "Helps with game development and modding. Use action='inspect' to detect installed "
                    "engines/tools; action='prepare' to create a local workspace; action='preview_install' to "
                    "show the allowlisted package and permissions; action='install' only after the user "
                    'explicitly confirms the named tool and accepts installation on Windows. Never install '
                    'games, mods, or executables silently.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'inspect | prepare | preview_install | install'},
                                   'tool_id': {'type': 'STRING',
                                               'description': 'godot | unity | blender | vscode | git | '
                                                              'sevenzip'},
                                   'game_name': {'type': 'STRING', 'description': 'Game name for a workspace'},
                                   'workspace_path': {'type': 'STRING',
                                                      'description': 'Optional local workspace path'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'True only after explicit user confirmation to '
                                                                'install'}},
                    'required': ['action']}},

    {'name': 'game_development',
     'description': 'Especialista seguro em criação de jogos 2D e 3D, programação, personagens, mapas, '
                    "animações, assets e mods. Use action='plan' para gerar o planejamento; 'scaffold' para uma "
                    "base mínima; 'full_scaffold' para criar a base da engine com design, personagem, mapa, "
                    "assets, performance e testes; 'design' para documentos de game design; 'character' para "
                    "controlador/estados de personagem; 'map' para estrutura de nível; 'assets' para briefing "
                    "visual; 'performance' para otimização; 'animation' para modelos de animação; 'mod_template' "
                    "para uma estrutura de mod revisável; 'quality' para pipeline de produção, QA, triagem de "
                    "bugs, plano de animação e manifesto de assets; 'prototype' ou 'vertical_slice' para um "
                    "protótipo jogável pequeno com escopo, design técnico e checklist; 'review' ou 'debug' para "
                    "detectar riscos e padrões perigosos; e 'check' para validar sintaxe Python. Engines "
                    'aceitas: godot, unity, unreal, blender, babylon, phaser ou generic, incluindo aliases como '
                    'Unreal 5 e Godot 4. Nunca executa código, instala engines, baixa assets, burla DRM, '
                    'autenticação ou anti-cheat silenciosamente.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'plan | scaffold | full_scaffold | prototype | '
                                                             'vertical_slice | design | character | map | assets '
                                                             '| performance | animation | mod_template | quality '
                                                             '| production | qa | debug | review | check'},
                                   'engine': {'type': 'STRING',
                                              'description': 'godot | unity | unreal | blender | babylon | '
                                                             'phaser | generic'},
                                   'description': {'type': 'STRING',
                                                   'description': 'Objetivo e mecânicas do jogo'},
                                   'genre': {'type': 'STRING',
                                             'description': 'Gênero do jogo, como plataforma, RPG, corrida ou '
                                                            'estratégia'},
                                   'platform': {'type': 'STRING',
                                                'description': 'Plataforma-alvo, como PC fraco, Android, web ou '
                                                               'console'},
                                   'art_style': {'type': 'STRING',
                                                 'description': 'Direção de arte, como pixel art, low poly, '
                                                                'anime ou realista estilizado'},
                                   'project_name': {'type': 'STRING', 'description': 'Nome do projeto'},
                                   'project_path': {'type': 'STRING',
                                                    'description': 'Pasta local do projeto; use caminho dentro '
                                                                   'do workspace escolhido'},
                                   'overwrite': {'type': 'BOOLEAN',
                                                 'description': 'Substituir arquivos existentes; use apenas com '
                                                                'autorização explícita'}},
                    'required': ['action']}},

    {'name': 'game_studio',
     'description': 'Estúdio leve para planejar e prototipar jogos: gênero, narrativa, trilogia, personagens, '
                    'batalhas, animação, música e programação. Gera Markdown e esqueletos de código em prévia; '
                    'salvar exige confirmed=true. Não executa código nem burla anti-cheat. Para instalar engines '
                    'use game_workspace com preview_install e confirmação; para gerar mídia use game_media.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | preview | save | narrative | trilogy | '
                                                             'characters | battles | animation | music | '
                                                             'programming'},
                                   'game_name': {'type': 'STRING', 'description': 'Nome do jogo'},
                                   'title': {'type': 'STRING', 'description': 'Alias para game_name'},
                                   'engine': {'type': 'STRING',
                                              'description': 'godot | unity | unreal | blender | babylon | '
                                                             'phaser | generic'},
                                   'genre': {'type': 'STRING', 'description': 'Gênero e subgênero'},
                                   'premise': {'type': 'STRING', 'description': 'Premissa ou conceito'},
                                   'themes': {'type': 'ARRAY',
                                              'items': {'type': 'STRING'},
                                              'description': 'Temas narrativos'},
                                   'titles': {'type': 'ARRAY',
                                              'items': {'type': 'STRING'},
                                              'description': 'Até três títulos da trilogia'},
                                   'characters': {'type': 'ARRAY',
                                                  'items': {'type': 'STRING'},
                                                  'description': 'Personagens a estruturar'},
                                   'battle_systems': {'type': 'ARRAY',
                                                      'items': {'type': 'STRING'},
                                                      'description': 'Tipos de batalha'},
                                   'animation_style': {'type': 'STRING', 'description': 'Direção de animação'},
                                   'mood': {'type': 'STRING', 'description': 'Clima musical'},
                                   'system': {'type': 'STRING', 'description': 'Sistema de programação'},
                                   'project_path': {'type': 'STRING',
                                                    'description': 'Pasta local para salvar design'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para gravar os artefatos'}},
                    'required': ['action']}},

    {'name': 'game_media',
     'description': 'Gera pacotes de mídia para jogos sob demanda: imagens conceituais locais, storyboard de '
                    'vídeo quando disponível e briefing musical. A prévia não grava; generate exige '
                    'confirmed=true. Não envia arquivos privados, não altera o áudio do Rafael e áudio real '
                    'depende de provedor configurado.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | preview | generate'},
                                   'project_path': {'type': 'STRING', 'description': 'Pasta local do projeto'},
                                   'game_name': {'type': 'STRING', 'description': 'Nome do jogo'},
                                   'engine': {'type': 'STRING',
                                              'description': 'godot | unity | unreal | blender | babylon | '
                                                             'phaser | generic'},
                                   'items': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Itens visuais, no máximo 8'},
                                   'prompt': {'type': 'STRING', 'description': 'Direção visual opcional'},
                                   'provider': {'type': 'STRING', 'description': 'local | configured'},
                                   'video': {'type': 'BOOLEAN', 'description': 'Gerar storyboard de vídeo'},
                                   'overwrite': {'type': 'BOOLEAN',
                                                 'description': 'Substituir arquivos existentes'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para gravar mídia'}},
                    'required': ['action']}},

    {'name': 'game_environment',
     'description': 'Cria sob demanda pacotes leves de ambiente para jogos: paisagens, cenários exploráveis, '
                    'cidades, cavernas, masmorras, arenas e labirintos, com mapa lógico, prévia SVG, guia de '
                    'importação e perfis de partículas com limite para PCs fracos. A prévia não grava; create '
                    'exige confirmed=true. Não instala engines, não executa código, não baixa assets e não '
                    'altera projetos existentes sem confirmação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING', 'description': 'status | preview | create'},
                                   'game_name': {'type': 'STRING', 'description': 'Nome do jogo'},
                                   'title': {'type': 'STRING', 'description': 'Alias para game_name'},
                                   'engine': {'type': 'STRING',
                                              'description': 'godot | unity | unreal | blender | phaser | '
                                                             'babylon | generic'},
                                   'environment_type': {'type': 'STRING',
                                                        'description': 'paisagem | cidade | masmorra | labirinto '
                                                                       '| arena | interior | caverna | floresta'},
                                   'biome': {'type': 'STRING', 'description': 'Bioma ou atmosfera do ambiente'},
                                   'perspective': {'type': 'STRING',
                                                   'description': 'primeira pessoa | terceira pessoa | top-down '
                                                                  '| lateral'},
                                   'map_size': {'type': 'STRING', 'description': 'small | medium | large'},
                                   'zones': {'type': 'ARRAY',
                                             'items': {'type': 'STRING'},
                                             'description': 'Áreas do cenário, até 20'},
                                   'particle_effects': {'type': 'ARRAY',
                                                        'items': {'type': 'STRING'},
                                                        'description': 'Efeitos de partículas desejados, até 8'},
                                   'performance_profile': {'type': 'STRING',
                                                           'description': 'ultra_lite | lite | balanced'},
                                   'project_path': {'type': 'STRING',
                                                    'description': 'Pasta local para criar assets/environment'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para gravar o pacote local'}},
                    'required': ['action']}},

    {'name': 'minecraft_studio',
     'description': 'Estúdio Minecraft (Java 26.3). profile=neoforge cria um mod NeoForge COMPILÁVEL (Gradle, '
                    'neoforge.mods.toml, itens e blocos registrados, aba criativa, texturas, traduções, receitas) '
                    'com habilidades dash, fire_burst, heal, frost, lightning e teleport; action=build gera o .jar; '
                    'action=install copia o .jar para .minecraft/mods (precisa de JDK 25: action=setup_java baixa '
                    'um portátil); action=versions consulta se há NeoForge mais novo. Também gera datapack, '
                    'resourcepack, esqueleto Fabric, modelos 3D, NPCs, partículas, sons e estruturas. Use preview '
                    'para planejar; create/build/install/setup_java exigem confirmed=true (a pessoa aprova na tela).',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | preview | create | validate | build | '
                                                             'install | setup_java | versions'},
                                   'project_name': {'type': 'STRING', 'description': 'Nome do mod/projeto'},
                                   'namespace': {'type': 'STRING',
                                                 'description': 'Mod id: minúsculas, números e _, ex. rafael_magic'},
                                   'profile': {'type': 'STRING',
                                               'description': 'neoforge | datapack | resourcepack | fabric | full'},
                                   'minecraft_version': {'type': 'STRING',
                                                         'description': 'latest (padrão, 26.3)'},
                                   'items': {'type': 'ARRAY',
                                             'description': 'Itens do mod (máx. 24). Sem isto usa 5 itens de exemplo.',
                                             'items': {'type': 'OBJECT',
                                                       'properties': {
                                                           'id': {'type': 'STRING', 'description': 'id minúsculo, ex. ice_wand'},
                                                           'name': {'type': 'STRING', 'description': 'Nome em português'},
                                                           'ability': {'type': 'STRING',
                                                                       'description': 'dash | fire_burst | heal | frost | lightning | teleport (opcional)'},
                                                           'cooldown': {'type': 'INTEGER',
                                                                        'description': 'Recarga em ticks (20 = 1 s)'}},
                                                       'required': ['id', 'name']}},
                                   'blocks': {'type': 'ARRAY',
                                              'description': 'Blocos do mod (máx. 12). Sem isto cria 1 bloco de cristal.',
                                              'items': {'type': 'OBJECT',
                                                        'properties': {
                                                            'id': {'type': 'STRING', 'description': 'id minúsculo'},
                                                            'name': {'type': 'STRING', 'description': 'Nome em português'},
                                                            'light': {'type': 'INTEGER', 'description': 'Luz 0-15'},
                                                            'hardness': {'type': 'NUMBER', 'description': 'Dureza (pedra = 1.5)'}},
                                                        'required': ['id', 'name']}},
                                   'mods_dir': {'type': 'STRING', 'description': 'Pasta mods (padrão .minecraft/mods)'},
                                   'description': {'type': 'STRING', 'description': 'Descrição do mod'},
                                   'project_path': {'type': 'STRING', 'description': 'Pasta local do projeto'},
                                   'task': {'type': 'STRING', 'description': 'build | compileJava (só para build)'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para create, build e setup_java'},
                                   'overwrite': {'type': 'BOOLEAN',
                                                 'description': 'Permite substituir arquivos existentes somente '
                                                                'com confirmação'}},
                    'required': ['action']}},

    {'name': 'game_production',
     'description': 'Coordena uma produção local de conteúdo para jogos: personagem, NPC, arma, item, cenário, '
                    'partículas e capa, com atlas/sprites PNG reais, mapa lógico, manifesto de importação e '
                    'registro de código por engine. Use status para conhecer os limites, preview para planejar '
                    'sem gravar, create somente após confirmação explícita e validate para conferir o lote. Não '
                    'instala engines, não executa builds, não baixa assets e não substitui arquivos sem '
                    'overwrite=true e confirmação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | preview | create | validate'},
                                   'game_name': {'type': 'STRING', 'description': 'Nome do jogo'},
                                   'title': {'type': 'STRING', 'description': 'Alias para game_name'},
                                   'engine': {'type': 'STRING',
                                              'description': 'godot | unity | unreal | blender | babylon | '
                                                             'phaser | generic'},
                                   'project_path': {'type': 'STRING', 'description': 'Pasta local do projeto'},
                                   'description': {'type': 'STRING',
                                                   'description': 'Premissa, mecânicas e referências do jogo'},
                                   'art_style': {'type': 'STRING',
                                                 'description': 'Direção de arte para os assets'},
                                   'assets': {'type': 'ARRAY',
                                              'items': {'type': 'STRING'},
                                              'description': 'character | npc | weapon | item | environment | '
                                                             'particle | key_art; vazio gera o lote completo'},
                                   'character_name': {'type': 'STRING',
                                                      'description': 'Nome ou papel do personagem principal'},
                                   'npc_name': {'type': 'STRING', 'description': 'Nome ou papel do NPC'},
                                   'weapon_name': {'type': 'STRING', 'description': 'Nome ou tipo da arma'},
                                   'item_name': {'type': 'STRING', 'description': 'Nome ou tipo do item'},
                                   'environment': {'type': 'STRING',
                                                   'description': 'paisagem | cidade | masmorra | labirinto | '
                                                                  'arena | interior | caverna | floresta'},
                                   'particle_effects': {'type': 'ARRAY',
                                                        'items': {'type': 'STRING'},
                                                        'description': 'Efeitos desejados para o cenário, até '
                                                                       'oito'},
                                   'performance_profile': {'type': 'STRING',
                                                           'description': 'ultra_lite | lite | balanced'},
                                   'overwrite': {'type': 'BOOLEAN',
                                                 'description': 'Substituir assets existentes somente após '
                                                                'confirmação explícita'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Obrigatório para criar ou sobrescrever '
                                                                'arquivos'}},
                    'required': ['action']}},

    {'name': 'game_profiles',
     'description': 'Cria perfis locais de jogos, faz diagnóstico pontual de CPU/RAM/disco e prepara backup de '
                    'saves. Não altera clocks, voltagens, drivers, anti-cheat, processos ou entradas de '
                    'teclado/mouse; ativação e backup exigem confirmação.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'status | diagnose | library_inventory | list | '
                                                             'create | activate | backup_preview | backup_saves '
                                                             '| mod_manifest | mod_compare | stream_profile'},
                                   'game_name': {'type': 'STRING', 'description': 'Nome do jogo'},
                                   'profile_id': {'type': 'STRING', 'description': 'ID do perfil'},
                                   'name': {'type': 'STRING', 'description': 'Nome do perfil'},
                                   'preset': {'type': 'STRING',
                                              'description': 'low | balanced | quality; preferência informativa'},
                                   'process_name': {'type': 'STRING',
                                                    'description': 'Nome opcional do processo para referência'},
                                   'path': {'type': 'STRING', 'description': 'Pasta de biblioteca ou mod local'},
                                   'path_b': {'type': 'STRING',
                                              'description': 'Segunda pasta de mod para comparação somente '
                                                             'leitura'},
                                   'save_paths': {'type': 'ARRAY',
                                                  'items': {'type': 'STRING'},
                                                  'description': 'Pastas/arquivos de saves para prévia ou '
                                                                 'backup'},
                                   'output_path': {'type': 'STRING', 'description': 'Destino do backup ZIP'},
                                   'resolution': {'type': 'STRING',
                                                  'description': 'Resolução de referência para checklist de '
                                                                 'transmissão'},
                                   'recording_path': {'type': 'STRING',
                                                      'description': 'Pasta de gravação informada pelo usuário; '
                                                                     'não é iniciada automaticamente'},
                                   'confirmed': {'type': 'BOOLEAN',
                                                 'description': 'Necessário para ativar perfil ou criar backup'}},
                    'required': ['action']}},

    {'name': 'face_registry',
     'description': "Manages the local face registry. Use action='enroll' only when the user explicitly asks to "
                    "register a person; action='recognize' to identify people already registered through the "
                    "webcam; action='list' to show registrations; action='delete' only after the user explicitly "
                    "names the person to remove; action='repair' only after the user explicitly asks to "
                    'repair/install OpenCV. Face data remains on this computer. The recognize result includes '
                    'registered_count, faces_detected and message: explain these diagnostics instead of saying '
                    "only 'no match'. Recognition is a convenience feature, never authentication. Repair removes "
                    'conflicting OpenCV wheels and requires a restart.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'enroll | recognize | list | delete | repair'},
                                   'name': {'type': 'STRING',
                                            'description': "Person's chosen local name, required for "
                                                           'enroll/delete'},
                                   'camera_index': {'type': 'INTEGER',
                                                    'description': 'Webcam index, normally 0'}},
                    'required': ['action']}},

    {'name': 'youtube_video',
     'description': "Controls YouTube. Use for: playing videos, summarizing a video's content, getting video "
                    'info, or showing trending videos.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'play | summarize | get_info | trending (default: '
                                                             'play)'},
                                   'query': {'type': 'STRING', 'description': 'Search query for play action'},
                                   'save': {'type': 'BOOLEAN',
                                            'description': 'Save summary to Notepad (summarize only)'},
                                   'region': {'type': 'STRING',
                                              'description': 'Country code for trending e.g. TR, US'},
                                   'url': {'type': 'STRING', 'description': 'Video URL for get_info action'}},
                    'required': []}},

    {'name': 'screen_process',
     'description': 'Captures the screen or webcam image and lets you analyze it. MUST be called when user asks '
                    'what is on screen, what you see, look at camera, analyze my screen, etc. You have NO visual '
                    'ability without this tool. After the image is captured it is sent directly to you — '
                    "describe what you see and answer the user's question. When using camera: the live view "
                    'stays open until user says close it or calls close_camera.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'angle': {'type': 'STRING',
                                             'description': "'screen' to capture display, 'camera' for webcam. "
                                                            "Default: 'screen'"},
                                   'text': {'type': 'STRING',
                                            'description': 'The question or instruction about the captured '
                                                           'image'}},
                    'required': ['text']}},

    {'name': 'game_updater',
     'description': 'THE ONLY tool for ANY Steam or Epic Games request. Use for: installing, downloading, '
                    'updating games, listing installed games, checking download status, scheduling updates. '
                    'ALWAYS call directly for any Steam/Epic/game request. NEVER use browser_control or '
                    'web_search for Steam/Epic.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'action': {'type': 'STRING',
                                              'description': 'update | install | list | download_status | '
                                                             'schedule | cancel_schedule | schedule_status '
                                                             '(default: update)'},
                                   'platform': {'type': 'STRING',
                                                'description': 'steam | epic | both (default: both)'},
                                   'game_name': {'type': 'STRING',
                                                 'description': 'Game name (partial match supported)'},
                                   'app_id': {'type': 'STRING',
                                              'description': 'Steam AppID for install (optional)'},
                                   'hour': {'type': 'INTEGER',
                                            'description': 'Hour for scheduled update 0-23 (default: 3)'},
                                   'minute': {'type': 'INTEGER',
                                              'description': 'Minute for scheduled update 0-59 (default: 0)'},
                                   'shutdown_when_done': {'type': 'BOOLEAN',
                                                          'description': 'Shut down PC when download finishes'}},
                    'required': []}},

    {'name': 'show_image',
     'description': 'Mostra na tela uma imagem do que o usuário pedir (ex.: "quero ver uma vaca"). Busca no '
                    'Wikimedia Commons, abre no visualizador do Windows e apaga o arquivo temporário depois. '
                    'Sempre chame esta ferramenta quando pedirem para ver/mostrar uma imagem.',
     'parameters': {'type': 'OBJECT',
                    'properties': {'query': {'type': 'STRING',
                                             'description': 'O que a imagem mostra, em inglês para melhores resultados (ex.: cow)'},
                                   'keep_seconds': {'type': 'INTEGER',
                                                    'description': 'Segundos até apagar o arquivo (padrão 180)'}},
                    'required': ['query']}},
    __import__('actions.game_buddy', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.minecraft_bot', fromlist=['DECLARATION']).DECLARATION,
    __import__('actions.leisure_hub', fromlist=['DECLARATION']).DECLARATION,
]
