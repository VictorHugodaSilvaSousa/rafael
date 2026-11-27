# Rafael

Assistente pessoal **local-first** para Windows, com voz, tela, equipe de agentes de IA e autonomia controlada. Ele ouve, fala, vê a tela, abre programas, pesquisa na web com fontes confiáveis, escreve arquivos, organiza pastas e trabalha sozinho em objetivos longos, **sempre com um humano aprovando o que é sensível**.

> Princípio central: o modelo de IA é tratado como um componente **não confiável** que *sugere* ações. Quem decide é o código do Rafael: validação, política de permissões, aprovação humana, limites de tempo e auditoria.

**Autor:** Victor Hugo da Silva Sousa ([victorhugodasilvasousapcvh@gmail.com](mailto:victorhugodasilvasousapcvh@gmail.com))

> **Licenças, leia antes de usar.** Este repositório tem duas partes com licenças diferentes:
> - [`legacy/v164`](legacy/v164) (o assistente em si) deriva do projeto **MARK L, de FatihMakes**, licenciado sob **Creative Commons BY-NC 4.0**: crédito ao autor original e **uso não comercial**. Veja [`legacy/v164/NOTICE.md`](legacy/v164/NOTICE.md).
> - [`src/rafael`](src/rafael) (o núcleo seguro reescrito) e o restante da raiz seguem a [LICENSE](LICENSE) (todos os direitos reservados).

---

## Sumário

1. [O que ele faz](#o-que-ele-faz)
2. [Como funciona](#como-funciona)
3. [Habilidades](#habilidades)
4. [A equipe de agentes](#a-equipe-de-agentes)
5. [Autonomia](#autonomia)
6. [Pesquisa com fontes confiáveis](#pesquisa-com-fontes-confiáveis)
7. [Segurança e privacidade](#segurança-e-privacidade)
8. [A interface (a ilha)](#a-interface-a-ilha)
   - [Personalização e adaptação ao aparelho](#personalização-e-adaptação-ao-aparelho)
   - [O Rafael no celular](#o-rafael-no-celular)
9. [Instalação e primeiros passos](#instalação-e-primeiros-passos)
10. [Configuração](#configuração)
11. [Estrutura do repositório](#estrutura-do-repositório)
12. [Testes](#testes)
13. [Limitações conhecidas](#limitações-conhecidas)
14. [Créditos](#créditos)

---

## O que ele faz

| Área | Exemplos do que você pede |
|---|---|
| **Conversar por voz ou texto** | "Rafael, o que tenho para hoje?", conversa em tempo real pelo Gemini Live, ou 100% local com Ollama |
| **Controlar o PC** | abrir programas e sites, clicar, digitar, escrever no campo onde você está, ver e ler a tela, controlar música e volume |
| **Pesquisar** | pesquisa profunda com fontes ranqueadas por confiança, datas e explorando o site oficial |
| **Organizar arquivos** | analisar a estrutura de uma pasta e dizer o que ela é, organizar o escritório, achar duplicados, backup em ZIP |
| **Trabalhar sozinho** | objetivos de várias etapas em segundo plano, tarefas agendadas, gatilhos ("quando chegar arquivo novo em Downloads, resuma") |
| **Estudar e planejar** | plano de estudos, flashcards com revisão espaçada, planejador diário, matriz de decisão |
| **Programar** | escrever e revisar código, mentor de programação, criar sites e apps leves, criar jogos e mods |
| **Agir no celular** | abrir apps, links, discador, alarme, mídia e volume no seu Android conectado por cabo (ADB), com aprovação |
| **Ter a sua cara** | temas e cor de destaque, posição, tamanho e transparência da ilha; adapta-se sozinho a notebook ou desktop, bateria e tela |
| **Ter uma equipe** | 9 agentes de IA com voz, rosto e memória próprios que dividem o trabalho |

## Como funciona

```
 você (voz ou texto)
        |
        v
 +--------------------+     +-----------------------------+
 |  Entrada           |     |  Cérebro                    |
 |  - Gemini Live     |---->|  - Gemini Live (voz)        |
 |  - Vosk offline    |     |  - Ollama / OpenAI-compat.  |
 |  - texto na ilha   |     |    (local, sem internet)    |
 +--------------------+     +--------------+--------------+
                                           | o modelo SUGERE uma ferramenta
                                           v
                              +-----------------------------+
                              |  tool_router                |
                              |  valida os argumentos       |
                              +--------------+--------------+
                                             v
                              +-----------------------------+
                              |  PORTÃO DE APROVAÇÃO HUMANA |
                              |  (core/human_approval.py)   |
                              |  sensível? pergunta a você  |
                              +--------------+--------------+
                                             v
                  +-------------+-------------+--------------+
                  | 130         | Equipe de   | Autonomia:   |
                  | habilidades | 9 agentes   | objetivos,   |
                  | (ferramentas)|            | gatilhos...  |
                  +-------------+-------------+--------------+
```

1. **Entrada.** A voz vai para o Gemini Live (resposta falada em tempo real) ou, no modo local, é transcrita no próprio PC com Vosk. Também dá para digitar na ilha ou na janela.
2. **Cérebro.** O modelo entende o pedido e escolhe uma ferramenta. Se a cota do Gemini acabar ou a conexão cair, os objetivos continuam sozinhos no Ollama local.
3. **Roteador.** `core/tool_router.py` recebe a chamada, valida os argumentos e consulta o portão de aprovação.
4. **Aprovação.** Ferramentas que agem no mundo real (enviar mensagem, apagar, desligar, digitar e clicar, criar tarefas agendadas...) abrem um diálogo na tela e **só rodam se você aprovar**. Sem resposta no prazo, a resposta é "não".
5. **Execução e relato.** A ferramenta roda, o resultado volta ao modelo e o Rafael responde. Cada decisão de aprovação fica registrada em um log de auditoria.

## Habilidades

São **130 ferramentas** em seis categorias. A lista completa, gerada do catálogo, está em [docs/habilidades.md](docs/habilidades.md). Um resumo:

| Categoria | O que cobre | Algumas habilidades |
|---|---|---|
| **Comunicação, web e conectividade** (17) | navegar, pesquisar, e-mail, mensagens, monitores de sites, ponte com o celular | `web_search`, `browser_control`, `open_app`, `email_digest`, `send_message`, `site_change_monitor`, `mobile_companion` |
| **Programação, arquivos e dados** (13) | código, arquivos, planilhas, mentoria, GitHub | `code_helper`, `file_controller`, `project_organizer`, `dev_agent`, `app_builder`, `programming_mentor`, `github_research` |
| **Mídia e jogos** (18) | imagens, vídeo, criação de jogos e mods, copiloto de jogo | `media_tools`, `game_development`, `minecraft_studio`, `game_buddy`, `youtube_video`, `show_image` |
| **Produtividade e conhecimento** (30) | escrita, estudo, planejamento, memória, pesquisa, decisões | `escrever`, `study_coach`, `daily_planner`, `knowledge_vault`, `research_dossier`, `agent_memory`, `autonomous_goal`, `scheduled_task`, `rotinas`, `decision_matrix` |
| **Sistema, segurança e automação** (49) | controle do PC, monitoramento, segurança defensiva, a equipe de IAs | `computer_control`, `screen_vision`, `desktop_control`, `system_status`, `security_guardian`, `power_control`, `pc_audio`, `phone_control`, `ias_stark`, `chamar_agente` |
| **Agentes e orquestração** (3) | planejar e executar tarefas compostas | `super_agent`, `agent_orchestrator`, `rafael_engine_v2` |

Destaques de comportamento:

- **Escrever onde você está.** "Escreve aqui" identifica a janela em que você estava digitando e cola o texto lá (recusa páginas de login, senha e pagamento).
- **Abrir programas e sites de verdade.** Ele confirma que o programa abriu (contagem de processos); para nomes de sites ("abre o Google") abre o endereço no navegador padrão e avisa que não consegue confirmar o carregamento.
- **Analisar pastas.** A habilidade `project_organizer` com `analyze` identifica o tipo (Python, Node, Java, Unity, mundo de Minecraft, vault do Obsidian, coleção de fotos...), explica o papel de cada subpasta e aponta problemas. É só leitura e nunca abre `.env`, chaves ou tokens.
- **Música e mídia.** Controla play, pausa, próxima, volta ao início do vídeo e avança ou volta 10 s pelo controle de mídia do Windows. Pausa a música sozinho quando você entra numa reunião (Meet, Zoom, Teams), vendo só o título das janelas.
- **Voz curta e natural.** Os agentes falam só as primeiras frases; o relatório inteiro fica na tela. Números, siglas e links são lidos de forma falável.

## A equipe de agentes

Nove agentes, cada um com **voz, rosto, jeito de pensar, modelo de IA opcional e memória próprios**. Eles conversam entre si numa "Sala" e podem assumir tarefas de verdade (não só opinar).

| Agente | Papel |
|---|---|
| **JARVIS** | coordena a equipe e divide pedidos grandes |
| **EDITH** | pesa riscos e decisões; tem poder de veto no debate |
| **SEXTA-FEIRA** | prazos, datas e cronogramas |
| **VISAO** | tela e câmera |
| **PULSO** | mede tempos de resposta e ajusta a latência |
| **FAXINA** | procura arquivos velhos e move para quarentena (nunca apaga) |
| **OFICINA** | melhorias no software |
| **ESCUDO** | segurança; desconfia de sites falsos e golpes |
| **GRANDE SABIO** | conserta o próprio código do Rafael: registra falhas, propõe remendos mínimos, **e só aplica com a sua aprovação** (com backup, testes e desfazer automático) |

Formas de trabalhar em equipe:

- **Kanban com trabalho em paralelo** (`equipe`): JARVIS divide o pedido em cartões e os agentes trabalham ao mesmo tempo.
- **Maestro** (`ias_stark action=maestro`): pesquisador, analista, redator e revisor em fila; cada um usa o trabalho do anterior, o revisor aponta furos, o redator corrige uma vez e a entrega fica salva em arquivo.
- **Esquadrões** com papéis de permissão limitada: engenharia (`@arquiteto`, `@dev`, `@qa`), operação do PC (`@triagem`, `@guardiao`, `@operador`) e estudos (`@tutor`, `@examinador`, `@corretor`).
- **IA própria por agente**: modelo, temperatura, método de pensar e memória de até 12 notas (aprendem quando você aceita ou recusa uma resposta). O próprio Rafael tem uma "mente" ajustável (modos rápido, equilibrado e profundo, princípios permanentes).

## Autonomia

- **Objetivos em segundo plano** (`autonomous_goal`): planejam, usam as ferramentas, conferem o resultado e relatam. Limite de passos e de tempo.
- **Verificação independente (VAR)**: antes de entregar, um árbitro confere o relatório contra o pedido (regras locais mais um juiz de IA). Se achar furo, o objetivo volta uma vez para corrigir; se continuar ruim, o relatório sai marcado como "não aprovado".
- **Tarefas agendadas e rotinas**: rodam por horário ou frase. Criar uma exige a sua aprovação.
- **Gatilhos de arquivo**: "quando chegar arquivo novo em Downloads, faça X". Só a sua frase cria um gatilho.
- **Liberação por pasta**: "pode criar arquivos na pasta X por 1 hora" deixa o Rafael ler e criar arquivos lá sem perguntar a cada passo, **nunca** sobrescrever, apagar, mover ou enviar mensagem.
- **Retomar de verdade**: cada ferramenta usada vira uma etapa salva; ao retomar, o objetivo recebe o que já foi feito para não repetir.
- **Reserva de IA**: cota do Gemini (erro 429) ou rede instável faz o objetivo continuar no Ollama local.
- **Pasta de trabalho dos agentes**: `Documents/Rafael_Trabalho/` com `entrada/`, `saida/` e `projetos/`, cada uma com um `CONTEXTO.md` (para que serve e o que já foi feito).

## Pesquisa com fontes confiáveis

A pesquisa profunda (`web_search mode=research`) não só junta resultados:

- **Confiança das fontes**: oficial (`.gov.br`, `.edu.br`, bancas) pesa mais que imprensa, referência, blog e rede social; cada fonte aparece rotulada.
- **Datas e anos**: avisa quando a fonte é de ano anterior e traz as linhas de cronograma da página em perguntas do tipo "quando sai".
- **Exploração do site**: abre o site oficial e segue os links relevantes (chamada, resultado, edital, cronograma), só dentro do mesmo site.
- **Equipe ajudando**: SEXTA-FEIRA procura datas, ESCUDO procura o site oficial e desconfia de endereços falsos, EDITH procura confirmação e avisa quando as fontes divergem.
- **Respeita bloqueios**: se um site usa captcha ou barreira anti-robô, o Rafael **não contorna**: avisa e entrega o link para você abrir no seu navegador. O texto das páginas é tratado como dado não confiável, nunca como instrução.

## Segurança e privacidade

O foco é que **as informações de quem usa o PC (o dono e a família) não saiam por causa do Rafael**. As proteções são código, não pedidos ao modelo de IA. Detalhes, limites e como conferir: [docs/privacidade.md](docs/privacidade.md) e [SECURITY.md](SECURITY.md).

**Três modos de privacidade** (`"privacy": {"mode": "..."}` no config, ou digite "modo privacidade ..."; o modelo não consegue mudar o modo):

| Modo | O que acontece |
|---|---|
| `local_only` | **Nada vai para a nuvem.** Gemini bloqueado no código (voz, texto, tela, arquivos); só Ollama, Vosk e a voz do Windows. |
| `protected` (padrão) | A nuvem só recebe dado do PC **mascarado** (CPF, CNPJ, cartão, e-mail, telefone, endereço, senhas...). A voz vai para o Google. |
| `open` | Sem proteção, por escolha explícita. |

**Barreiras que valem para todas as ferramentas** (rodam antes de qualquer uma):

- **Pastas protegidas:** pasta de outro usuário do Windows, perfis de navegador, credenciais do Windows, WhatsApp/Telegram/Signal, e-mail local, chaves SSH, `.env`, cofres de senha e arquivos de senha nunca são lidos. Você pode proteger mais: "proteja a pasta X".
- **Janelas sensíveis:** com banco, mensageiro, e-mail, gerenciador de senhas ou página de login na frente, a tela não é lida.
- **Endereços que levam dados:** URL com senha, texto longo ou codificado, CPF ou e-mail dentro, ou da rede local é barrada (é assim que uma página mal-intencionada tenta fazer o assistente vazar informação).
- **Travas intocáveis:** nenhuma ferramenta lê ou reescreve a configuração, os arquivos de privacidade nem os módulos de segurança.
- **Guarda único no SDK do Gemini:** toda chamada à nuvem, de qualquer ferramenta, é bloqueada (modo local), mascarada e registrada em um só lugar.
- **Registro do que saiu:** `memory/egress_audit.jsonl` guarda só tipo, tamanho e hora, nunca o conteúdo. Pergunte "o que saiu do PC hoje?".

**Aprovação humana** para tudo que age no mundo real:

- Ferramentas sensíveis (enviar mensagem, digitar e clicar, preencher formulários, apagar, desligar, criar tarefas agendadas) sempre perguntam, e o diálogo avisa quando uma mensagem carrega dado pessoal. Enviar **arquivo ou foto da câmera** ao Google também sempre pergunta, dizendo qual arquivo.
- Liberações por tempo ("libere o controle do PC por 30 minutos") ou por pasta só nascem de uma frase **sua**, nunca do modelo, e nunca cobrem apagar, desligar, reiniciar, encerrar processo ou enviar mensagem.

**Outros princípios:**

- **Local-first e sem telemetria.** Dá para rodar 100% no PC. O código não envia estatísticas a ninguém.
- **Segredos no cofre do Windows.** A chave do Gemini sai do arquivo de configuração e vai para o Gerenciador de Credenciais. Nada com cara de segredo é enviado a um modelo da nuvem.
- **Servidores locais fechados.** O painel escuta só em `127.0.0.1` (rede local só por opção, com chave e criptografia); a ponte do celular só aceita IP privado com token.
- **Autoconserto com freio.** O Grande Sábio só altera `core/*.py` e `actions/*.py`, no máximo 40 linhas por remendo, sem padrões perigosos, com backup, testes completos e desfazer automático, e **só aplica com a sua aprovação**.
- **Quarentena, não exclusão.** A faxina move arquivos para uma pasta de quarentena; nada é apagado automaticamente.
- **Auditoria.** Toda decisão de aprovação é gravada em `memory/approval_audit.jsonl`.
- Dados gerados em uso (`memory/`, `config/api_keys.json`) estão no `.gitignore` e **nunca devem ser versionados**.

**Para quem divide o PC com a família:** use uma conta do Windows para cada pessoa (o Rafael tem as permissões de quem o abriu) e, para a maior garantia, o modo `local_only`.

Para o modelo de ameaça do núcleo reescrito, veja [docs/security.md](docs/security.md).

## A interface (a ilha)

Uma "ilha" flutuante no topo da tela, no estilo Dynamic Island:

- **Fechada**: uma pílula com a música tocando, ou a hora e o estado do Rafael. Aparece um alerta quando algo grave acontece (por exemplo, sem conexão).
- **Aberta** (clique; duplo clique, Esc ou o tempo fecham): seis abas.
  - **Início**: hora, data e estado.
  - **Música**: título, artista, barra de tempo e controles (volume, voltar e avançar 10 s, anterior, play/pausa, parar, próxima).
  - **Ações**: 16 atalhos do que o Rafael sabe fazer (analisar pasta, ordenar escritório, faxina, pesquisar, escrever aqui, abrir programa, times de código/PC/estudos, parar tudo...).
  - **Andamento**: objetivos rodando agora, com cancelar e ver a entrega.
  - **Rafael**: falar com ele, ver o que o microfone entendeu ("Ouvi: ...") e avisos do sistema.
  - **Equipe**: os rostos dos nove agentes (clique para chamar um) e a conversa da Sala.
- Fica **atrás** dos outros programas quando fechada, e tem um ícone na bandeja do sistema para chamá-la de volta.
- A janela grande (painel) continua disponível pela aba Ações ou pela bandeja.

Rostos próprios: coloque `assets/agents/<nome>.png` (por exemplo `jarvis.png`) para usar uma imagem sua no lugar do desenho.

### Personalização e adaptação ao aparelho

- **Adapta-se ao aparelho:** o Rafael vê se é notebook ou desktop, se está na tomada ou na bateria, a RAM, os núcleos e a tela, e escolhe um **modo de energia** (economia, normal, desempenho). Em economia ele consulta e anima menos, e desliga os trabalhadores de fundo; tirou o notebook da tomada, o modo muda sozinho em até 30 s. O tamanho da ilha acompanha a tela (compacta em 1366x768, maior em telas grandes).
- **Personalizável:** 7 temas (Lima, Ciano HUD, Roxo, Rosa, Laranja, Claro, Alto contraste), cor de destaque à sua escolha, 6 posições para a ilha, tamanho (80% a 150%) e transparência. Muda ao vivo, pela página **Ajustes** ou por frases: "tema roxo", "ilha embaixo à direita", "ilha maior", "transparência 80%", "modo economia", "perfil do dispositivo".
- Detalhes: [docs/personalizacao.md](docs/personalizacao.md).

### O Rafael no celular

A ferramenta `phone_control` age no **celular Android** ligado ao PC pelo ADB (Depuração USB): abre aplicativos (confirmando se ficaram na tela), links, discador e editor de SMS já preenchidos, alarmes, timers, mídia, volume, brilho e Wi-Fi. Tudo que muda o celular pede aprovação (ou use "libere o celular por 30 minutos"); ele **nunca** digita PIN, toca na tela, lê mensagens ou liga e envia SMS sozinho. Testado com um celular simulado, ainda não com um aparelho real. Como ligar e limites: [docs/celular.md](docs/celular.md).

## Instalação e primeiros passos

**Requisitos:** Windows 10/11, Python 3.11 ou 3.12 (também testado em 3.14), microfone e caixas de som para a voz. Opcionais: chave da API do Gemini (voz em tempo real) e [Ollama](https://ollama.com/download) (IA local).

```powershell
git clone <este-repositório>
cd rafael
# liga o Rafael (cria o ambiente e instala as dependências na primeira vez)
.\INICIAR_RAFAEL.vbs          # sem janela de terminal
# ou, para ver o terminal e diagnosticar:
.\INICIAR_RAFAEL.bat
```

Na primeira execução o script cria o ambiente virtual, instala o perfil Lite (`requirements-lite.txt`) e copia `legacy/v164/config/api_keys.example.json` para `legacy/v164/config/api_keys.json`. **Edite esse arquivo** e coloque a sua chave do Gemini em `gemini_api_key` (ou use só o Ollama, veja abaixo). Depois da primeira abertura a chave é movida para o cofre do Windows.

Guia rápido de uso e solução de problemas: [COMECE_AQUI.md](COMECE_AQUI.md).

### Só com IA local (sem chave e sem internet)

1. Instale o Ollama e baixe um modelo: `ollama pull llama3.2:3b`
2. Em `config/api_keys.json`: `"llm_provider": "ollama"` (já é o padrão do exemplo).
3. Sem chave do Gemini o Rafael usa a voz do Windows e o reconhecimento Vosk, tudo no PC.

## Configuração

O arquivo `legacy/v164/config/api_keys.json` (criado a partir do exemplo) controla, entre outros:

| Opção | O que faz |
|---|---|
| `assistant_name`, `user_name` | como o Rafael se chama e como te chama |
| `gemini_api_key`, `live_model`, `live_voice` | voz em tempo real pelo Gemini Live |
| `llm_provider`, `llm_url`, `llm_model` | IA local (Ollama ou compatível com OpenAI) |
| `wake_word` | palavra de ativação; `required: false` faz ele ouvir sem precisar chamar o nome |
| `island` | `false` desliga a ilha e volta ao avatar flutuante |
| `meeting` | `{"enabled": false}` desliga a pausa automática da música em reuniões |
| `performance` | perfil de desempenho (`auto`, lite, full), limites de CPU e processos em segundo plano |
| `email`, `telegram`, `home_assistant_http`, `mqtt`, `correios` | integrações opcionais, todas desligadas por padrão |

Tudo que consome recursos ou age sozinho nasce **desligado** e só liga por pedido seu.

## Estrutura do repositório

```
rafael/
├── legacy/v164/               o assistente (voz, ilha, agentes, 130 habilidades)
│   ├── main.py                programa principal e laço do Gemini Live
│   ├── ui.py, ui_island.py,   interface: janela, ilha, menu lateral, rostos
│   │   ui_shell.py, ui_faces.py
│   ├── core/                  cérebro: aprovação humana, roteador de ferramentas,
│   │                          equipe de agentes, autonomia, pesquisa, voz, mente
│   ├── actions/               as habilidades (uma por arquivo)
│   ├── core/tool_catalog/     declaração das ferramentas para o modelo
│   ├── dashboard/, android/   painel web local e app Android de apoio
│   └── tests/                 mais de mil testes
├── src/rafael/                núcleo seguro reescrito (API local, executor de ferramentas,
│                              permissões, auditoria)  -> docs/nucleo-seguro.md
├── docs/                      arquitetura, segurança, decisões e lista de habilidades
├── scripts/, installer/       tarefas de verificação e instalador do núcleo seguro
└── tests/                     testes do núcleo seguro
```

## Testes

```powershell
cd legacy\v164
.venv\Scripts\python.exe -m pytest -q          # assistente
cd ..\..
python scripts\tasks.py check                  # núcleo seguro: pytest, ruff, mypy, bandit, segredos
```

Os testes não fazem chamadas de rede reais nem executam ações destrutivas: chamadas perigosas do sistema são bloqueadas durante a execução.

## Limitações conhecidas

- **Windows em primeiro lugar.** Muitas habilidades usam APIs do Windows (controle de mídia, vozes, janelas). Parte do código herdado também roda em macOS e Linux, sem garantia.
- A voz em tempo real depende do **Gemini Live** (internet e chave), e **no modo protegido a voz vai para o Google**; para voz 100% no PC use `local_only` (Ollama + Vosk). A sessão é renovada periodicamente pelo servidor e o Rafael reconecta sozinho.
- A rede local do Windows (`127.0.0.1`) precisa estar saudável: sem ela o Python não inicia o motor assíncrono. O Rafael detecta e avisa.
- O celular só é controlado por **Android com ADB** (cabo ou Wi-Fi); não há app do Rafael rodando dentro do celular ainda, e iPhone não é suportado.
- Páginas com captcha ou login (Instagram, por exemplo) **não** são lidas: ele não contorna bloqueios.
- Parte da documentação em `legacy/v164/docs` é histórica, de versões anteriores.

## Créditos

- **Victor Hugo da Silva Sousa**: autor das modificações, das versões v56 a v164 e do núcleo `src/rafael`.
- **FatihMakes**: autor do projeto original **MARK L**, base do assistente em `legacy/v164` (CC BY-NC 4.0). Esta cópia foi bastante modificada; veja [legacy/v164/NOTICE.md](legacy/v164/NOTICE.md).
- O código foi desenvolvido com a ajuda de assistentes de IA.
