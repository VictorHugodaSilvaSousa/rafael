# Guia de Poderes do Rafael

O Rafael agora reúne as habilidades já disponíveis em uma **Central de Comando**. Ela funciona localmente e por demanda: consultar poderes, diagnósticos e planos não inicia monitoramentos, não envia dados e não modifica o áudio ou o microfone.

## Novos comandos de raciocínio e proteção limitada

| Diga ao Rafael | Resultado |
|---|---|
| “Me ajude a decidir entre A e B.” | Cria uma matriz de decisão local com pesos e justificativa. |
| “Desmembre este objetivo por primeiros princípios.” | Separa fatos, suposições, limites e microtarefas. |
| “Ative o modo vigia por 10 minutos.” | Ativa a webcam somente com confirmação e encerra automaticamente entre 1 e 60 minutos. |

> O bloqueio por proximidade não promete RSSI ou distância em metros. Nesta versão, a consulta de Bluetooth é limitada ao `bluetoothctl` no Linux e não inicia automaticamente no Windows. O controle térmico permanece consultivo: o Rafael não força ventoinhas nem altera firmware.

## Começo rápido

| Diga ao Rafael | Resultado esperado | Alteração imediata |
|---|---|---|
| `Rafael, mostre seus poderes.` | Exibe os seis pacotes de habilidades. | Não. |
| `Rafael, como está meu computador?` | Faz uma fotografia pontual do perfil e das capacidades locais. | Não. |
| `Rafael, me dê um resumo do dia.` | Mostra tarefas, sessão e modo de trabalho atual. | Não. |
| `Rafael, quais comandos você tem?` | Apresenta exemplos em português. | Não. |
| `Rafael, recomende habilidades para estudar programação.` | Indica os recursos adequados sem acioná-los. | Não. |

## Pacotes principais

| Pacote | O que o Rafael pode ajudar a fazer | Exemplos de pedido |
|---|---|---|
| **Central do PC** | Diagnóstico pontual, perfil automático, modos de trabalho, nota rápida e organização da tela. | `Rafael, faça um diagnóstico do PC.` |
| **Proteção pessoal** | Auditoria local, inicialização, saída segura e avaliação de risco antes de ações sensíveis. | `Rafael, avalie se instalar uma engine precisa de confirmação.` |
| **Produtividade** | Tarefas, sessões de foco, notas, projetos e planilhas locais. | `Rafael, organize minhas tarefas de hoje.` |
| **Estudo e criação** | Tutoria, programação, pesquisa, jogos, cenários, efeitos, sites e aplicativos. | `Rafael, monte um roteiro para criar um jogo leve.` |
| **Celular e casa** | Continuidade de sessão, Bluetooth, casa inteligente opcional e Rafael Wake. | `Rafael, mostre o plano para acordar meu PC pelo celular.` |
| **Evolução supervisionada** | Propostas de skills locais e reversíveis. | `Rafael, proponha uma habilidade para abrir o Google.` |

## Roteiros de criação

O Rafael consegue preparar um roteiro em prévia antes de criar ou alterar arquivos. Os roteiros disponíveis são **estudo**, **programação**, **jogo**, **aplicativo** e **conteúdo**.

> Exemplo: diga **“Rafael, monte um roteiro para criar um jogo leve.”** O Rafael deverá organizar a escolha de engine, a primeira mecânica, um cenário simples e uma etapa de teste de desempenho antes de expandir o projeto.

## Segurança e privacidade

O Rafael deve pedir confirmação explícita antes de instalar ou remover programas, mudar energia ou notificações, modificar ou apagar arquivos, conectar serviços, acionar monitoramentos contínuos, enviar dados ou controlar dispositivos. A central usa a checagem prévia para explicar esse requisito sem executar a ação.

## Plugins e conversa Live

O botão **◈ PLUGIN MANAGER** lista arquivos declarativos da pasta `plugins/` sem executar o seu código. Cada plugin inicia desligado, pode ser autorizado ou revogado com confirmação e aparece como **QUEBRADO** se o manifesto tiver erro ou conflito com o núcleo. Nesta versão, a autorização não executa a função `run()` do arquivo; ela é uma camada segura de inventário e consentimento, sem carregamento automático de código.

As preferências opcionais `adaptive_tone` e `directed_speech_only` usam apenas instruções de conversa compatíveis. Os campos experimentais de diálogo afetivo, áudio proativo e compressão de contexto não são ativados por padrão para não aumentar o risco de uma rejeição 1007/1008 da sessão Live. Consulte **GUIA_PLUGINS_E_LIVE.md** para o modelo de arquivo, comandos e configuração correta.

## Sentinela Local

O botão **◉ LOCAL SENTINEL** oferece monitores opt-in de rede, portas locais, processos, temperatura compatível, área de transferência, USB, tela, energia e dispositivos de áudio. A Sentinela nasce desligada e cada alteração de firewall, processo, área de transferência, plano de energia ou inicialização do Windows exige confirmação no momento da ação. Consulte **GUIA_SENTINELA_LOCAL.md** para comandos, limites e ativação.

O recurso **Rafael Wake** é destinado ao Android na rede Wi-Fi local. Ele envia um Magic Packet; o despertar real deve ser confirmado com um teste físico, inicialmente com o PC em suspensão.

## Validação local

Na pasta do Rafael, execute os comandos abaixo para checar a central e os testes sem alterar o áudio ou o microfone:

```bat
cd Mark-L-main
.venv\Scripts\python.exe -m compileall -q actions\rafael_command_center.py main.py core\tool_catalog.py
.venv\Scripts\python.exe -m pytest -q tests\test_rafael_command_center.py tests\test_catalog_lazy_loading.py
```

Se o ambiente virtual tiver outro nome, use o interpretador Python que já inicia o Rafael. Os recursos opcionais permanecem desligados até um comando direto e uma confirmação quando necessária.
