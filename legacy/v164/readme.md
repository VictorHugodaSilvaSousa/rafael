# ⚙️ MARK L (50)
### The Ultimate Cross-Platform Personal AI Assistant — By FatihMakes

> 📺 **[Watch the full setup video on YouTube](https://www.youtube.com/@FatihMakes)**

A real-time voice AI that can hear, see, understand, and control your computer — on any OS. Supports Windows, macOS, and Linux. Built on the Gemini Live API for native audio streaming, delivering zero subscriptions and total digital autonomy.

---

## ✨ Overview

MARK L is where the assistant stops being a tool and starts being a presence. It remembers yesterday's conversation, watches the topics you care about, and speaks first when it has something worth saying. The goal of this build was continuity — Rafael should feel like it never fully left, even after you close it.

It's not just an assistant — it's an extension of your digital life.

---

## 🚀 Capabilities

### Core Features
| Feature | Description |
|---|---|
| 🎙️ Real-time Voice | Ultra-low latency conversation in any language via Gemini Live API |
| 🖥️ System Control | Launch apps, adjust volume/brightness, WiFi, shortcuts, power — all by voice |
| 🧩 Autonomous Tasks | High-level planning for complex multi-step goals via agent mode |
| 👁️ Visual Awareness | Real-time screen capture and webcam vision piped into your main Gemini session |
| 🧠 Persistent Memory | Deeply remembers projects, preferences, and personal context across sessions |
| ⌨️ Hybrid Input | Seamlessly switch between keyboard typing and voice commands |
| 🌅 Morning Briefing | On first boot: greets you, reads the time, recaps yesterday, and fetches live news |
| 🔔 Proactive 2.0 | Time-aware, context-aware check-ins — knows the time of day, your projects, and what you've been discussing |
| 🗓️ Session Memory | Summarises each conversation and mentions it naturally next morning — consumed after use, never repeats |
| 👁️‍🗨️ Background Monitoring | User-configured topic watching — checks for new headlines once a day and alerts naturally |
| 📊 Hardware Monitoring | Continuous CPU, RAM, GPU and temperature telemetry with localized voice alerts |
| 🌤️ Weather Report | Live weather data for your city, personalized from memory |
| 🗺️ Dynamic Content Panel | Scrollable display layer beneath the HUD that renders web results, news, and search data |
| 🔍 Multi-Mode Web Search | `news` / `research` / `price` / `compare` / `search` — Gemini Grounded first, DDG fallback |
| ⏰ Smart Reminders | OS-native scheduled notifications (Windows Task Scheduler / macOS LaunchAgent / Linux systemd) |
| ✈️ Flight Finder | Live flight price and availability lookup |
| 🎮 Game Updater | Checks and triggers game updates on Steam and Epic Games on demand |
| 📂 File Processor | Read, summarize, and answer questions about local files |
| 💻 Code Helper | Inline code review, debugging, and generation |
| 🌐 Browser Control | Open URLs, navigate tabs, and interact with the browser by voice |
| 📨 Send Message | Compose and send messages through WhatsApp, Telegram, and more |
| 🎬 YouTube Control | Search, play, and control YouTube playback by voice |
| 🎵 Media Control | Play/pause, next/previous track, mute and volume control |
| 🎯 Focus Mode | Reversible Do Not Disturb mode with explicit confirmation |
| 🖱️ Desktop Control | Taskbar, window management, and desktop-level operations |
| 🧑‍💻 Silent Language Memory | Detects spoken language on first use — all future sessions adapt automatically |
| 📱 Remote Dashboard | Control the assistant from your phone via QR code pairing |
| ⚡ Auto-Start on Boot | Registers with the OS startup system (registry / LaunchAgent / .desktop) |
| 📋 Clipboard Intelligence | Copy any text → floating panel with Translate / Summarise / Explain / Fix |
| 🎨 Assistant Customization | Change the assistant name and your name from the UI — takes effect immediately |

---

## 🆕 What's New in Mark L

### 🗓️ Session Memory — Rafael Remembers Yesterday
At the end of every session, Rafael generates a 1-2 sentence summary of what was discussed and saves it to memory. The next morning, it's mentioned naturally in the briefing:
> *"Good morning, sir — it's 09:15. Yesterday you were working on the Mark L background monitoring feature. Fetching today's headlines now."*

The summary is consumed immediately after use — it never repeats in future briefings and adds zero long-term bloat to memory.

### 👁️‍🗨️ Background Monitoring — Rafael Watches While You're Away
Tell Rafael to monitor any topic and it checks for new developments once a day using DuckDuckGo news. When a headline changes, it reports back naturally in your language:
> *"Efendim, takip ettiğiniz yapay zeka haberlerinde bir gelişme var: Google yeni bir model duyurdu."*

Fully opt-in — Rafael monitors nothing without being explicitly asked. Crypto, financial, and trading topics are blocked at the code level regardless of what is requested. Same headline never triggers twice.

### 🔔 Proactive System 2.0 — Context-Aware, Time-Aware, Non-Repetitive
The proactive engine was rebuilt from the ground up. Instead of a generic check-in after 15 minutes of silence, Rafael now:
- Knows the **time of day** — morning tone differs from evening tone
- Knows your **active projects** from memory and can ask how something is going
- Knows your **monitored topics** and can bring one up naturally
- Knows **what you were just talking about** (last 8 conversation turns)
- **Rotates** between three focus areas so it never opens with the same line twice
- Has a 20-minute cooldown (up from 10) — less intrusive, more meaningful

### 👁️ Instant Vision Acknowledgment — No More Silent Waiting
When you ask Rafael to look at your screen or camera, it no longer goes silent while processing. It immediately says something natural ("Looking at your screen now, sir" / "Ekrana bakıyorum efendim") while the capture runs. The actual analysis follows as the next response.

### 📰 Parallel News Search — First Result Wins
News queries now run Gemini Grounded Search and DuckDuckGo news simultaneously in two threads. Whichever delivers a valid result first is used; the other is silently discarded. A Gemini 503 error no longer delays results — the DDG fallback is already running in parallel.

---

## 🗺️ Mark Roadmap

| Mark | Focus |
|---|---|
| **XLVIII** | Instant interrupt · parallel news · two-phase briefing · exponential backoff · vision cooldown |
| **XLIX** | Auto-start · clipboard intelligence · assistant customization |
| **L** | Session memory · background monitoring · proactive 2.0 · instant vision · parallel news search |
| **LI+** | Plugin system · email · quiz mode · calorie counter · calendar |

---

## ⚡ Quick Start

No Windows, execute `start_mark.bat`. O inicializador cria o ambiente virtual, instala as dependências na primeira execução e cria automaticamente `config/api_keys.json` a partir do modelo. Na primeira execução, ele pausa para você preencher sua chave do Gemini; depois, basta executar o mesmo arquivo para iniciar o assistente.

O `start_mark.bat` deve ser o método recomendado para instalar e iniciar o projeto. A execução manual continua disponível apenas para diagnóstico:

### Visão e reconhecimento local

Quando a câmera estiver ativa, o Rafael pode reconhecer pessoas previamente cadastradas. Para cadastrar alguém, diga **“cadastrar meu irmão como João”** ou use a ação de registro quando solicitado; a câmera fará algumas capturas e salvará apenas representações numéricas locais em `memory/face_registry.json`. As imagens não são enviadas para a nuvem por esse recurso. Para consultar os cadastros, diga **“listar pessoas cadastradas”**; para remover, diga **“remover o cadastro de João”**.

O reconhecimento periódico analisa aproximadamente três quadros por segundo e consulta o cadastro local sem reler o arquivo do disco a cada quadro. Se não houver pessoas cadastradas, o Rafael deve orientar o cadastro; se não houver rosto no quadro, deve sugerir iluminação, distância, permissão da câmera e posicionamento; se houver rosto sem correspondência, deve informar que a pessoa ainda não está cadastrada. Para desligá-lo temporariamente, abra o Prompt de Comando na pasta do projeto e execute `set MARK_FACE_RECOGNITION=0` antes de iniciar o `start_mark.bat`. Esse reconhecimento é uma conveniência e não deve ser usado como autenticação de segurança.

### Modo híbrido e programação local

A configuração de exemplo já deixa `llm_provider` como `ollama`, `llm_model` como `llama3.2:3b` e `local_code_enabled` como `true`. Assim, o Rafael tenta usar um modelo local para escrever, explicar, editar e corrigir código; quando uma tarefa precisar de visão, contexto maior ou o modelo local não estiver disponível, ele pode usar o Gemini configurado como fallback. A instalação do Ollama e o download do modelo não são feitos silenciosamente: devem ser autorizados pelo usuário e podem ser realizados na etapa de instalação assistida.

Para um computador com 16 GB de RAM e Radeon RX 550, começaremos com um modelo pequeno e limites de geração moderados. Se o Ollama já estiver instalado, o comando típico para preparar o modelo será `ollama pull llama3.2:3b`; se não estiver, aguarde a etapa de instalação assistida antes de executar esse comando.

### Jogos, mods e engines

A ação de workspace detecta ferramentas comuns, como Godot, Unity Hub, Blender, Visual Studio Code, Git e 7-Zip, e pode criar uma estrutura local para cada jogo com pastas de código, mods, assets, builds, backups e anotações. O Rafael não instala executáveis, jogos ou mods silenciosamente. Qualquer instalação precisa de confirmação explícita e, no Windows, é encaminhada pelo `winget` quando existe um identificador confiável.

### Informações financeiras

O módulo financeiro é somente informativo: consulta cotações e variações, preços de cripto, históricos e alertas locais. Ele não possui credenciais de corretora e não pode comprar, vender, transferir dinheiro ou executar ordens. Cada consulta deve ser interpretada com o horário e a fonte retornados, porque preços podem atrasar ou mudar rapidamente. Para decisões relevantes, confira os dados em fontes oficiais e considere orientação profissional.

### Fotos e vídeos

A ação de mídia analisa imagens localmente usando formato, dimensões, tamanho e metadados básicos. Para vídeos, usa amostragem de quadros em intervalos, duração, resolução e brilho médio, evitando carregar todo o vídeo na memória. Também pode criar miniaturas e extrair quadros localmente. Análise semântica avançada e geração criativa por IA ficam no modo híbrido e só devem ser usadas quando o usuário permitir o envio ao provedor configurado.

### Wi-Fi Sensing experimental

O recurso verifica se o adaptador e o driver expõem informações CSI adequadas antes de solicitar confirmação. Adaptadores comuns normalmente fornecem apenas estado da conexão e intensidade do sinal, o que não é suficiente para afirmar que alguém caiu, entrou no cômodo ou se levantou. Quando CSI não está disponível, o Rafael não oferece uma habilitação impossível: informa a limitação e, se solicitado, pode apenas consultar conectividade/RSSI sem inferir pessoas ou movimentos. O Rafael não captura conteúdo de rede, não injeta pacotes e não escaneia vizinhos.

### Monitor semanal de inicialização

O arquivo `install_weekly_startup_monitor.bat` pode criar uma tarefa semanal aos domingos às 09:00, somente depois da confirmação no próprio Windows. O monitor compara os itens de inicialização e avisa quando encontra algo novo, inclusive por voz. Ele não mede causalmente que um programa acrescentou exatamente determinado número de segundos ao boot e nunca remove um item sem nova confirmação explícita. Para remover a tarefa, use `schtasks /Delete /TN "Rafael Startup Monitor" /F`.

### Comandos explícitos e arquivos aceitos

O Rafael possui comandos separados para as tarefas do projeto. Você pode pedir, por exemplo, **“analisar esta foto”**, **“analisar este vídeo por amostragem”**, **“extrair o texto deste PDF”**, **“analisar este CSV”**, **“abrir este Excel”**, **“ler este ODS”**, **“extrair os links deste HTML”**, **“revisar este código”**, **“verificar as engines instaladas”**, **“preparar um workspace para meu mod”**, **“consultar a cotação”**, **“verificar o suporte de Wi-Fi Sensing”**, **“listar programas que iniciam com o Windows”** ou **“comparar a inicialização desta semana”**. O processador aceita, entre outros, imagens, vídeos, áudio, PDF, DOCX, TXT, CSV, TSV, XLSX, XLS, ODS, JSON, XML, HTML, código, ZIP e apresentações.

Para manutenção, use **“verificar se o computador está ocioso”**, **“mostrar o plano de energia”**, **“procurar instalações órfãs”** ou **“procurar logs de crash”**. O diagnóstico não altera clocks e não apaga nada automaticamente. A limpeza de uma pasta ou a troca para Economia de energia exige que o Rafael mostre o alvo e receba uma confirmação explícita. Underclock de CPU/GPU não é aplicado genericamente, porque depende do modelo, driver e firmware e pode causar instabilidade; a alternativa segura é solicitar um plano de energia do próprio Windows.

```bash
pip install -r requirements.txt
python main.py
```

### Voz do assistente

A voz padrão foi configurada como `Kore`, com uma direção vocal calma, precisa, analítica e levemente andrógina, inspirada no tipo de presença digital solicitado, mas sem imitar exatamente uma personagem ou uma atriz específica. Para trocar a voz, edite `live_voice` em `config/api_keys.json`. Também é possível testar outra voz sem editar o arquivo, usando no Windows:

```bat
set MARK_LIVE_VOICE=Schedar
start_mark.bat
```

As vozes nativas disponíveis dependem do modelo Gemini Live utilizado. Se a voz escolhida não for aceita pelo modelo, remova `live_voice` ou use `Kore`, que permanece como padrão do projeto.

> ⚠️ **Installation Note:** Some OS-specific dependencies are not bundled in `requirements.txt` to keep the repo lightweight. If you hit a `ModuleNotFoundError`, install the missing package with `pip install <module_name>`.

---

## 📋 Requirements

| Requirement | Details |
| --- | --- |
| **OS** | Windows 10/11, macOS, or Linux |
| **Python** | 3.11 or 3.12 |
| **Microphone** | Required for voice interaction |
| **API Key** | Free Gemini API key (`config/api_keys.json`) |
| **Windows launcher** | `start_mark.bat` creates the virtual environment and starts the assistant |
| **Voice setting** | `live_voice` in `config/api_keys.json`, default `Kore` |

---

## 🗂️ Project Structure

```
Mark L/
├── main.py                   # Core loop — Gemini Live session, audio I/O, tool dispatch
├── ui.py                     # PyQt6 HUD — waveform, log panel, interrupt button, camera feed
├── setup.py                  # First-run configuration wizard
├── actions/
│   ├── web_search.py         # Gemini + DDG parallel search (news, research, price, compare)
│   ├── screen_processor.py   # Screen capture & webcam vision via Gemini Live
│   ├── background_monitor.py # User-configured topic watching — daily DDG check, no crypto
│   ├── proactive.py          # Proactive 2.0 — time/context/rotation-aware check-ins
│   ├── reminder.py           # OS-native scheduled notifications
│   ├── system_monitor.py     # CPU / RAM / GPU / temperature telemetry
│   ├── computer_settings.py  # Volume, brightness, WiFi, power
│   ├── computer_control.py   # Keyboard shortcuts, mouse, window management
│   ├── open_app.py           # Application launcher
│   ├── browser_control.py    # Web browser control
│   ├── file_controller.py    # File system operations
│   ├── file_processor.py     # Document reading and summarization
│   ├── send_message.py       # Messaging integration
│   ├── weather_report.py     # Live weather data
│   ├── flight_finder.py      # Flight search
│   ├── youtube_video.py      # YouTube playback control
│   ├── game_updater.py       # Game update management (Steam / Epic)
│   ├── code_helper.py        # Code review and generation
│   ├── dev_agent.py          # Developer task agent
│   └── desktop.py            # Desktop and taskbar control
├── memory/
│   ├── memory_manager.py     # Load/save long_term.json — sessions, monitors, identity
│   └── long_term.json        # Persistent store: identity, preferences, projects, sessions, monitors
├── core/
│   └── prompt.txt            # Assistant personality and tool-routing rules
├── config/
│   ├── api_keys.json         # API key, OS setting, assistant name, user name, voice
│   └── api_keys.example.json  # Safe template without a real API key
└── start_mark.bat              # One-click Windows launcher
```

---

## ⚠️ License

Personal and non-commercial use only.
Licensed under **[Creative Commons BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)**.

---

## 👤 Connect with the Creator

Engineered by a developer building a real-world Rafael-style assistant.
⭐ **Star the repository to support the journey to Mark 100.**

| Platform | Link |
| --- | --- |
| YouTube | [@FatihMakes](https://www.youtube.com/@FatihMakes) |
| Instagram | [@fatihmakes](https://www.instagram.com/fatihmakes) |

### Monitoramento de recursos e layouts contextuais

O comando `resource_monitor` consulta CPU e RAM com uma amostra (`snapshot`) ou uma janela curta de amostras (`watch`). A coleta é limitada a dez amostras e a intervalos de 0,2 a 5 segundos para manter o Rafael leve em computadores fracos. O comando `system_status` continua disponível para o diagnóstico geral.

O comando `context_layout` pode detectar a atividade pela janela ativa (`detect`), montar um plano (`plan`) ou aplicar um plano (`apply`). A aplicação exige confirmação explícita, não encerra processos e não altera o papel de parede automaticamente. Exemplos: “mostre o uso de RAM e CPU”, “detecte se estou programando” e “monte um layout para jogos”.

O monitoramento contínuo não cria um loop infinito por comando; para alertas automáticos, o monitor de sistema existente trabalha em intervalos controlados e evita interromper uma conversa ativa.

### Monitoramento e painel remoto

O comando de monitoramento de recursos coleta amostras limitadas de CPU e RAM, sem manter um loop pesado. Use frases como **“monitorar CPU e RAM”**, **“mostrar uso de memória”** ou **“verificar desempenho”** para solicitar um diagnóstico. O layout contextual reconhece a janela ativa e apenas propõe um preset; a reorganização das janelas exige confirmação explícita.

O painel remoto autenticado oferece os endpoints locais `/api/notify` e `/api/panic`. O botão **NOTIFY** envia uma notificação de teste para ser lida pelo Rafael no PC. O botão **LOCK PC** aceita somente o bloqueio reversível da sessão do Windows, depois de uma confirmação no celular. Não há apagamento remoto de arquivos, desligamento forçado ou acesso público sem autenticação. O espelhamento automático de notificações de WhatsApp, SMS e outros aplicativos ainda requer um aplicativo companheiro no celular que envie os eventos para o painel local; o botão de teste permite validar o canal primeiro.

Todas as futuras alterações devem preservar o modo leve, revisar os módulos relacionados e adicionar comandos explícitos no despacho principal. A instalação continua sendo feita pelo `start_mark.bat`.


### Modos de automação do Rafael

Os modos abaixo são reversíveis e foram projetados para consumir poucos recursos. Como podem silenciar notificações ou trocar o plano de energia, exigem confirmação explícita antes de serem ativados ou restaurados.

| Modo | Comando de voz sugerido | Comportamento |
|---|---|---|
| Trabalho | “Rafael, ativar modo trabalho” | Silencia notificações e mantém o plano equilibrado. |
| Ultra Foco | “Rafael, ativar ultra foco” | Silencia notificações e não encerra processos automaticamente. |
| Jogo | “Rafael, ativar modo jogo” | Silencia notificações e solicita o plano Alto desempenho no Windows quando disponível. Não altera clocks. |
| Estudo | “Rafael, ativar modo estudo” | Silencia notificações e mantém energia equilibrada; prepara o fluxo de pesquisa e revisão. |
| Restaurar | “Rafael, restaurar modo normal” | Reativa notificações e tenta recuperar o plano de energia anterior. |
| Status | “Rafael, qual modo está ativo?” | Consulta somente o estado local, sem alterar o sistema. |

O comando estruturado equivalente é `work_mode` com `mode=work`, `ultra_focus`, `game`, `study`, `restore` ou `status`. Para alterações, a confirmação deve ser enviada como `confirmed=yes`. O modo de jogo não faz overclock, underclock, encerramento indiscriminado de processos, limpeza de memória ou alteração de drivers.

No modo Estudo, o Rafael pode pesquisar fontes atuais com `web_search` usando o modo `research`, analisar PDFs e documentos locais com `file_processor`, criar resumos, perguntas, flashcards e planos de estudo com o assistente local/híbrido e fornecer links de fontes. O usuário deve informar tema, nível, idioma e formato desejado. Arquivos desconhecidos não são executados automaticamente, e materiais baixados devem ser revisados antes de abrir.

Exemplos de pedidos:

```text
Rafael, ativar modo estudo.
Rafael, pesquise fontes acadêmicas sobre redes neurais e faça um resumo com referências.
Rafael, transforme este PDF em perguntas e flashcards.
Rafael, crie um plano de estudos de 30 dias para Python básico.
Rafael, restaurar o modo normal.
```


### Automação diária e segurança

| Recurso | Comando de voz | Ação estruturada |
|---|---|---|
| Resumo de caixa de entrada | “Rafael, leia os assuntos dos e-mails não lidos” | `email_digest(max_items=10)` |
| Modo Bom Dia | “Rafael, bom dia” | `morning_mode(open_tabs=true, include_email=true, city="...")` |
| Acender/apagar dispositivo | “Rafael, acenda a luz do escritório” | `home_assistant_http(domain="light", service="turn_on", entity_id="light.office", confirmed=true)` |
| Alternar tomada | “Rafael, alterne a tomada da mesa” | `home_assistant_http(domain="switch", service="toggle", entity_id="switch.desk", confirmed=true)` |
| Volume da casa | “Rafael, coloque o volume em 50%” | `home_assistant_http(domain="media_player", service="volume_set", entity_id="media_player.room", value=0.5, confirmed=true)` |
| Saída segura | “Rafael, vou dar uma saída” | `secure_leave(confirmed=true)` |

O resumo de e-mails usa IMAP em modo somente leitura, consulta apenas cabeçalhos de mensagens não lidas e não marca mensagens como lidas. O modo Bom Dia abre somente URLs `http`/`https` configuradas em `morning_work_urls`, lê compromissos de um arquivo `.ics` local se `calendar_ics_path` estiver configurado e prepara uma consulta de clima; a previsão atual deve ser obtida pelo recurso de clima/pesquisa, sem inventar valores.

O controle HTTP do Home Assistant aceita somente host local ou endereço IP privado, usa token armazenado localmente, exige confirmação e limita domínios e serviços a uma allowlist. A URL pública, comandos arbitrários, endpoints enviados por voz e serviços não permitidos são bloqueados.

O comando de saída segura desliga telas quando o sistema oferece essa API e tranca a sessão atual. Ele nunca desbloqueia, altera ou contorna a senha do Windows. Em todos os sistemas, uma falha parcial é informada sem derrubar o Rafael.


### Segurança local, webcam e proximidade

| Recurso | Comando estruturado |
|---|---|
| Status da sentinela | `security_sentinel(action="webcam_status")` |
| Iniciar sentinela de movimento | `security_sentinel(action="webcam_start", confirmed=true, send_telegram=false)` |
| Parar sentinela | `security_sentinel(action="webcam_stop")` |
| Captura pontual | `security_sentinel(action="webcam_snapshot", confirmed=true, send_telegram=false)` |
| Consultar login falho | `security_sentinel(action="login_alert", confirmed=true)` |
| Ver Bluetooth | `security_sentinel(action="proximity_status", address="AA:BB:CC:DD:EE:FF")` |
| Iniciar auto-lock | `security_sentinel(action="auto_lock_start", address="AA:BB:CC:DD:EE:FF", confirmed=true)` |
| Parar auto-lock | `security_sentinel(action="auto_lock_stop")` |
| Reconhecimento facial consultivo | `security_sentinel(action="face_presence", camera_index=0)` |
| Iniciar presença/afastamento | `security_sentinel(action="presence_start", camera_index=0, confirmed=true)` |
| Parar presença/afastamento | `security_sentinel(action="presence_stop")` |

A sentinela usa amostragem de baixa resolução e intervalo de dois segundos, com cooldown de alertas, para reduzir consumo. O envio ao Telegram fica desativado por padrão e só ocorre com `send_telegram=true` e `telegram.bot_token`/`telegram.chat_id` configurados localmente. A foto temporária é apagada após a tentativa de envio.

O auto-lock Bluetooth somente pode ser iniciado após confirmação, endereço válido e uma primeira leitura conectada; ele não bloqueia imediatamente um PC que já iniciou sem o telefone presente. O worker consulta a cada dez segundos e exige ausência contínua antes de bloquear, mas a leitura depende do suporte do sistema e do `bluetoothctl` disponível.

O reconhecimento facial e o monitor de presença são **consultivos**. Eles não liberam o PC, não respondem como substituto de autenticação, não alteram senhas e não desbloqueiam Windows. O monitor de presença usa detecção facial local em baixa frequência, pausa a mídia após dois minutos sem rosto e tenta retomá-la quando um rosto retorna. Em máquinas sem câmera, OpenCV ou sessão gráfica, o recurso falha de modo controlado.


## v160 — Performance Lite

Esta versão mantém as capacidades do Rafael, mas reduz o trabalho do caminho
comum:

- catálogo Live completo carregado somente quando necessário;
- voz rápida usa 16 ferramentas essenciais sem importar os 109 schemas;
- instalação padrão usa apenas o núcleo em `requirements-lite.txt`;
- dependências de web, documentos, automação e dashboard foram separadas;
- `setup.py` não baixa Chromium por padrão;
- pin do `google-genai` alinhado em 2.22.x;
- monitor NEAD respeita o papel de mediador/aluno e consulta conclusão por
  aluno, sem apresentar a própria conclusão do mediador como conclusão da turma.

Veja `docs/historico/AUDITORIA_PERFORMANCE_v160.md` para os testes e detalhes.
