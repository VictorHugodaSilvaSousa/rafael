# Catálogo completo de poderes e comandos do Rafael

**Versão:** Rafael v83 — Poderes locais consolidados  
**Perfil:** local-first, Lite/Auto por padrão, com recursos contínuos desligados até pedido direto.

> Os comandos abaixo são exemplos naturais em português. Você não precisa pronunciar o nome técnico da ferramenta: diga ao Rafael o que deseja fazer. Quando uma ação puder alterar arquivos, configurações, energia, conexões, dispositivos ou dados, o Rafael deve pedir uma **confirmação explícita** antes de executá-la.

## Regras gerais de segurança e desempenho

O Rafael consulta informações, cria planos e apresenta prévias sem iniciar monitores permanentes, sem enviar dados e sem alterar o computador. Câmera, microfone, Bluetooth, rede, automações, instalações, arquivos, desligamento, publicações e transações somente podem ser ativados depois de uma solicitação clara e, quando aplicável, confirmação explícita. O áudio e o microfone não são modificados pelas ferramentas da Central de Poderes.

| Termo | Significado |
|---|---|
| **Consulta** | Apenas lê, explica, planeja ou mostra um diagnóstico. Não altera nada. |
| **Prévia** | Mostra o plano, arquivos ou itens que seriam usados antes da execução. |
| **Confirmação** | Necessária antes de alterar arquivos, sistema, energia, conexões, dispositivos, monitoramento ou dados externos. |
| **Sob demanda** | Não fica ativo em segundo plano; é usado apenas quando você pede. |

## 1. Central, identidade e controle do PC

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `rafael_command_center` | “Rafael, mostre seus poderes.” | Mostra os pacotes Central do PC, Proteção, Produtividade, Estudo e Criação, Celular e Casa e Evolução supervisionada. | Não. |
| `capability_status` | “Rafael, quais recursos estão disponíveis?” | Informa quais capacidades locais estão prontas, opcionais ou indisponíveis. | Não. |
| `system_status` | “Rafael, como está meu computador?” | Mostra informações locais de CPU, memória, disco, bateria e processos, quando disponíveis. | Não. |
| `performance_profile` | “Rafael, qual perfil de desempenho está ativo?” | Consulta ou prepara o perfil Lite, Full ou Auto conforme o hardware. | Para alterar. |
| `resource_monitor` | “Rafael, verifique CPU e RAM agora.” | Faz uma leitura pontual de uso de recursos e pode preparar alertas opcionais. | Para monitoramento contínuo. |
| `work_mode` | “Rafael, prepare modo de foco.” | Prepara modos trabalho, estudo, jogo ou foco e suas preferências reversíveis. | Para ativar mudanças. |
| `context_layout` | “Rafael, organize a tela para estudar.” | Sugere ou prepara um layout de janelas adequado ao contexto. | Para mover ou alterar janelas. |
| `plugin_manager` | “Rafael, liste meus plugins.” | Lista manifestos declarativos locais, informa erros isoladamente e permite autorizar ou revogar o estado de um plugin. A descoberta não executa código de plugin. | Para ativar ou desativar. |
| `computer_settings` | “Rafael, diminua o volume.” | Controla volume, mídia, brilho, janelas, atalhos, abas, tela cheia, Wi-Fi e ações do teclado. | Para ações sensíveis. |
| `computer_control` | “Rafael, faça uma captura da tela.” | Executa controles individuais permitidos do PC com validação e limites. | Para controles que mudem o PC. |
| `power_control` | “Rafael, agende o desligamento em 30 minutos.” | Consulta, agenda, cancela desligamento ou reinicialização local. | Sempre para desligar ou reiniciar. |
| `power_monitor` | “Rafael, veja o status da energia.” | Verifica nobreak, bateria e energia quando o hardware expõe essa informação. | Para automação de desligamento. |
| `manage_monitor` | “Rafael, configure meus monitores.” | Consulta e prepara ajustes para telas, brilho e organização visual. | Para aplicar ajustes. |
| `automation_extras` | “Rafael, quais automações extras posso usar?” | Mostra ou prepara automações opcionais e limitadas do sistema. | Para ativar qualquer automação. |
| `light_automations` | “Rafael, deixe as automações leves desligadas.” | Consulta ou administra automações leves configuradas sob demanda. | Para iniciar ou mudar uma automação. |
| `identity_settings` | “Rafael, meu nome é Alex.” | Altera apenas o nome de exibição local do usuário ou assistente. | Sempre. |
| `skill_manager` | “Rafael, liste minhas habilidades locais.” | Lista, propõe, testa, ativa, desativa ou remove skills declarativas locais. | Para criar, alterar, ativar ou excluir. |
| `evolution_manager` | “Rafael, proponha uma habilidade para abrir o Google.” | Registra preferências limitadas, cria proposta reversível e testa em simulação. | Para aprovar, reverter ou apagar. |
| `shutdown_rafael` | “Rafael, encerre o assistente.” | Fecha o Rafael de forma limpa, sem desligar o Windows. | Sempre. |

## 2. Organização, arquivos, notas e planilhas

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `daily_planner` | “Rafael, organize minhas tarefas de hoje.” | Cria ou consulta planejamento diário, prioridades, sessões e pausas. | Para criar ou alterar tarefas. |
| `project_organizer` | “Rafael, crie um plano para meu projeto.” | Organiza projetos locais em etapas, pendências e próximos passos. | Para gravar ou reorganizar dados. |
| `reminder` | “Rafael, me lembre de beber água em 30 minutos.” | Cria lembretes e cronômetros locais. | Para criar, alterar ou remover. |
| `quick_notepad` | “Rafael, abra uma nota rápida.” | Abre, acrescenta texto e fecha um bloco de notas flutuante salvo localmente. | Para gravar ou fechar. |
| `context_capsule` | “Rafael, guarde o contexto deste trabalho.” | Prepara uma cápsula local de contexto para continuar uma tarefa depois. | Para salvar ou remover. |
| `knowledge_vault` | “Rafael, salve esse conhecimento localmente.” | Organiza conhecimento local em um cofre pesquisável e privado. | Para gravar, editar ou apagar. |
| `save_memory` | “Rafael, lembre que prefiro respostas curtas.” | Salva uma preferência local limitada para uso futuro. | Sempre para salvar, editar ou remover. |
| `file_controller` | “Rafael, liste os arquivos grandes da pasta Downloads.” | Lista, lê, encontra, cria, move, copia, renomeia, organiza ou remove arquivos. | Para criar, gravar, mover, copiar, renomear, organizar ou apagar. |
| `desktop_control` | “Rafael, organize minha área de trabalho.” | Lista, analisa, organiza ou limpa itens da área de trabalho e prepara papel de parede. | Para alterar a área de trabalho ou baixar imagem. |
| `file_processor` | “Rafael, analise este PDF.” | Analisa arquivos compatíveis e prepara extrações ou transformações locais. | Para gravar arquivos de saída. |
| `spreadsheet_pipeline` | “Rafael, mostre uma prévia da planilha antes de editar.” | Inspeciona, valida e prepara importação ou atualização de planilhas. | Para alterar ou salvar a planilha. |
| `student_spreadsheet` | “Rafael, crie uma planilha de alunos.” | Cria e administra a estrutura de uma lista de alunos. | Para criar, editar ou remover registros. |
| `student_import` | “Rafael, importe os nomes e me mostre uma prévia.” | Lê dados de alunos e exibe a prévia antes de qualquer escrita. | Para confirmar a importação. |
| `email_digest` | “Rafael, resuma meus e-mails não lidos.” | Lê somente assuntos de e-mails não lidos por IMAP configurado. | Não para consulta; exige configuração prévia. |
| `morning_mode` | “Rafael, prepare meu modo bom dia.” | Prepara resumo de agenda, e-mails e clima e pode abrir abas configuradas. | Para abrir abas ou usar integrações configuradas. |

## 3. Proteção, privacidade, câmera e auditoria

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `secure_leave` | “Rafael, vou sair; prepare a saída segura.” | Pode apagar telas suportadas e bloquear a sessão; nunca altera senha do Windows. | Sempre. |
| `security_guardian` | “Rafael, faça uma auditoria de segurança.” | Executa verificações defensivas locais e apresenta riscos ou recomendações. | Para ações corretivas. |
| `security_sentinel` | “Rafael, ative o modo vigia por 10 minutos.” | Consulta ou ativa a sentinela de webcam por **1 a 60 minutos**; também consulta falhas de login e presença. Bluetooth local só informa conexão quando `bluetoothctl` está configurado no Linux: não mede RSSI, não estima metros e não é ativado automaticamente no Windows. | Para câmera, alertas, fotos ou monitoramento. |
| `wifi_sensing` | “Rafael, meu adaptador suporta Wi-Fi Sensing?” | Verifica suporte real a CSI; não afirma detectar pessoas com RSSI comum. | Para habilitar, se suportado. |
| `startup_monitor` | “Rafael, verifique os programas da inicialização.” | Inventaria, compara e reporta itens de inicialização do Windows. | Para remover um item. |
| `system_maintenance` | “Rafael, veja possíveis arquivos órfãos.” | Diagnostica plano de energia, ociosidade, pastas órfãs e logs de crash. | Para limpar ou mudar plano de energia. |
| `face_registry` | “Rafael, cadastre um rosto com o nome João.” | Cadastra e reconhece rostos localmente quando o perfil de visão está instalado. Não desbloqueia o Windows. | Para usar câmera, cadastrar ou apagar registros. |
| `screen_process` | “Rafael, analise a tela atual.” | Captura ou processa a tela de forma local quando a dependência estiver instalada. | Sempre para capturar. |
| `close_camera` | “Rafael, feche a câmera.” | Fecha a visualização de câmera ao vivo. | Não. |
| `live_context` | “Rafael, explique o que estou vendo nesta aula.” | Trabalha com contexto de tela autorizado e pontual para ajudar nos estudos. | Sempre para capturar ou monitorar a tela. |
| `speech_coach` | “Rafael, analise meus vícios de linguagem.” | Analisa fala autorizada e produz orientação privada de oratória. | Sempre para captar ou analisar áudio. |

## 4. Navegador, pesquisa, comunicação e informações do dia a dia

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `open_app` | “Rafael, abra o Chrome.” | Abre aplicativo permitido localmente. | Para abrir um aplicativo. |
| `web_search` | “Rafael, pesquise buracos negros.” | Pesquisa na web e apresenta resultados conforme as fontes disponíveis. | Não; abrir links depende do pedido. |
| `quick_search` | “Rafael, busque lo-fi no YouTube.” | Abre pesquisa direta no Google ou YouTube no navegador padrão. | Não. |
| `browser_control` | “Rafael, abra o site do GitHub.” | Navega, pesquisa, lê, abre abas, captura páginas e preenche páginas web. | Para digitar, preencher, enviar ou fechar conteúdo. |
| `weather_report` | “Rafael, como está o clima hoje?” | Consulta previsão para a cidade indicada. | Não. |
| `youtube_video` | “Rafael, encontre um vídeo de Blender para iniciantes.” | Pesquisa ou abre conteúdo do YouTube de maneira orientada. | Não. |
| `send_message` | “Rafael, prepare uma mensagem para minha mãe.” | Prepara ou envia mensagens por integração configurada. | Sempre para enviar. |
| `delivery_tracker` | “Rafael, acompanhe este código dos Correios.” | Consulta status de uma entrega quando a fonte configurada estiver disponível. | Não para consulta; não acessa contas sem configuração. |
| `flight_finder` | “Rafael, pesquise voos para São Paulo.” | Pesquisa opções de voos para comparação; não compra passagens. | Não para pesquisa; nunca compra. |

## 5. Estudo, pesquisa, programação e pensamento crítico

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `study_coach` | “Rafael, me ensine lógica de programação.” | Explica matéria, cria exercícios, resumos, perguntas e rotinas de estudo. | Não para explicar; para salvar materiais. |
| `research_dossier` | “Rafael, faça uma pesquisa profunda sobre energia solar.” | Planeja ou executa pesquisa estruturada com síntese e fontes quando solicitado. | Para pesquisa externa, download ou geração de arquivo. |
| `programming_mentor` | “Rafael, explique este erro em Python.” | Explica, revisa, diagnostica, compara abordagens e cria exercícios de programação. | Não. |
| `technology_mentor` | “Rafael, me ensine Git e GitHub.” | Responde sobre tecnologia, lógica, redes, testes, IA, dados, DevOps e desenvolvimento. | Não. |
| `code_helper` | “Rafael, revise este arquivo Python.” | Explica, escreve, edita, executa ou compila código com lista permitida e tempo limitado. | Para escrever, executar, construir ou capturar tela. |
| `dev_agent` | “Rafael, planeje um site para minha loja.” | Planeja projetos com vários arquivos e define testes e estrutura. | Para criar arquivos, instalar, abrir editor, executar ou corrigir. |
| `app_builder` | “Rafael, crie o plano de um aplicativo simples.” | Orienta a criação leve de aplicativos, telas, fluxo e validação. | Para gerar arquivos, dependências ou builds. |
| `debate_simulator` | “Rafael, critique minha ideia como advogado do diabo.” | Procura falhas de lógica, riscos, objeções e contrargumentos no seu plano. | Não. |
| `decision_matrix` | “Rafael, me ajude a decidir entre o item A e o item B.” | Monta uma matriz local com critérios, pesos, notas e justificativa. O resultado é um apoio à decisão, não uma garantia. | Não; para salvar o resultado. |
| `first_principles_decon` | “Rafael, divida este problema em partes menores.” | Decompõe uma meta em fatos, suposições, restrições, microtarefas e primeira ação concreta. | Não; para salvar o plano. |

## 6. Criação de jogos, cenários, animação e mídia

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `game_workspace` | “Rafael, prepare um espaço para criar um jogo.” | Organiza um espaço de trabalho de jogo com foco no perfil leve. | Para criar pastas ou arquivos. |
| `game_development` | “Rafael, me ajude a criar um jogo 2D leve.” | Planeja mecânicas, arquitetura, engine e implementação de jogos. | Para criar ou alterar projeto. |
| `game_studio` | “Rafael, crie a ideia de um RPG.” | Cria conceito, história, personagens, batalhas, gênero e trilogia de jogo. | Não para planejamento; para gravar arquivos. |
| `game_media` | “Rafael, planeje a animação do personagem.” | Planeja arte, animação, música, sons e mídia para jogos. | Para gerar ou salvar mídia. |
| `game_environment` | “Rafael, faça o cenário e um labirinto para meu jogo.” | Planeja cenários, mapas lógicos, ambientes e efeitos de partículas com limites para PC fraco. | Para criar ou exportar arquivos. |
| `game_profiles` | “Rafael, qual modo devo usar para jogar?” | Prepara perfis de jogo e otimização reversível. | Para aplicar mudanças no PC. |
| `game_updater` | “Rafael, verifique atualização deste jogo.” | Consulta atualizações e prepara ações compatíveis para jogos e mods. | Para baixar, instalar ou alterar. |
| `media_tools` | “Rafael, analise este vídeo.” | Analisa mídia local, extrai quadros, miniaturas e cria imagem ou vídeo local básico. | Para criar saída ou sobrescrever arquivo. |
| `content_creator` | “Rafael, faça um roteiro para TikTok sobre este jogo.” | Cria títulos, descrições, hashtags, gancho, roteiro, CTA e checklist para TikTok, YouTube e Shorts. | Não publica; revisão humana é obrigatória. |

## 7. Celular, casa, Bluetooth e continuidade

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `home_assistant` | “Rafael, mostre o status da casa inteligente.” | Consulta, inicia ou encerra ponte local MQTT do Home Assistant configurada. | Sempre para iniciar ou parar. |
| `home_assistant_http` | “Rafael, desligue a luz da sala.” | Controla somente dispositivos permitidos do Home Assistant por endereço local privado. | Sempre. |
| `bluetooth_control` | “Rafael, veja meus dispositivos Bluetooth.” | Consulta e administra dispositivos Bluetooth suportados. | Para conectar, parear ou alterar algo. |
| `session_continuity` | “Rafael, prepare a continuidade para meu celular.” | Prepara abas, arquivos recentes e notas selecionadas para transferência autorizada. | Para conectar ou transferir. |
| `audio_routing` | “Rafael, qual caixa de som está ativa?” | Consulta ou prepara encaminhamento de áudio por cômodo, quando há dispositivos configurados. | Para alterar saída ou iniciar monitoramento. |

## 8. Renda, investimentos e mercado — somente análise

| Poder técnico | Exemplo de comando natural | O que faz | Confirmação |
|---|---|---|---|
| `income_advisor` | “Rafael, me dê ideias realistas para ganhar dinheiro online.” | Orienta sobre YouTube, freelancing, produtos digitais, investimentos e exercícios de aprendizado. Não promete lucro. | Para pesquisa externa quando solicitada. |
| `finance_info` | “Rafael, veja a cotação de PETR4.” | Mostra cotações, histórico e alertas locais para ações, ETFs e criptoativos. | Para criar ou alterar alertas; nunca opera no mercado. |

## 9. Comandos rápidos da Central de Poderes

Estes comandos não executam ações perigosas; eles ajudam você a escolher o pacote certo antes de usar uma ferramenta específica.

| Pedido | Resposta esperada do Rafael |
|---|---|
| “Rafael, mostre seus poderes.” | Lista todos os pacotes e exemplos. |
| “Rafael, quais comandos você tem?” | Exibe comandos em português. |
| “Rafael, como está meu computador?” | Executa diagnóstico pontual. |
| “Rafael, me dê um resumo do dia.” | Mostra tarefas e modo atual, sem modificar nada. |
| “Rafael, monte um roteiro para estudar.” | Exibe um plano de estudo em prévia. |
| “Rafael, monte um roteiro para criar um jogo.” | Exibe uma vertical slice leve em prévia. |
| “Rafael, crie o plano de um aplicativo.” | Exibe um plano de aplicativo em prévia. |
| “Rafael, avalie se esta ação é segura: instalar uma engine.” | Classifica o risco e informa se confirmação será necessária. |
| “Rafael, mostre o plano para acordar meu PC pelo celular.” | Exibe o plano local do Rafael Wake; não conecta nem envia pacote. |
| “Rafael, compare estas duas opções pelos meus critérios.” | Prepara uma matriz de decisão local. |
| “Rafael, decomponha este objetivo usando primeiros princípios.” | Mostra fatos, suposições e microtarefas em prévia. |
| “Rafael, como funcionam minhas proteções?” | Resume regras de privacidade, rede, monitoramento e confirmação. |

## Limites importantes

O Rafael não deve executar ordens de compra ou venda, transferir dinheiro, burlar senhas, desbloquear o Windows com reconhecimento facial, publicar conteúdo automaticamente, instalar ou remover programas sem confirmação, nem iniciar câmera, microfone, rede ou monitoramentos contínuos por conta própria. Recursos de visão, Gemini Live, Home Assistant, Bluetooth, Wake-on-LAN, e-mail, Telegram, dados de mercado e outras integrações dependem das permissões, credenciais, hardware e configurações locais.

Para o Rafael Wake, o sinal Wake-on-LAN é destinado ao **Android na mesma rede Wi-Fi local**. O aplicativo web serve para configuração e diagnóstico; o teste físico deve começar com o PC em suspensão antes de testar o PC desligado.
