# Sentinela Local v84 — arquitetura aprovada

## Objetivo

A Sentinela é um componente local de baixo consumo que pode iniciar com a sessão do Windows do usuário. Ela fica **desligada por padrão**, mesmo após a instalação, e somente inicia seus monitores após um comando explícito no Rafael. O modo de inicialização junto ao Windows apenas disponibiliza o agente; não concede permissão para bloquear rede, encerrar processos, modificar energia, limpar dados ou alterar áudio/microfone.

## Camadas

| Camada | Processo | Responsabilidade | Estado padrão |
|---|---|---|---|
| Núcleo | `actions/local_sentinel.py` | Preferências, limites, normalização de alertas e confirmação de ações | Inativo |
| Agente do Windows | `sentinel_agent.py` | Executa o núcleo com intervalos conservadores; grava alertas locais e usa aviso visual/sonoro somente se disponível | Não instalado |
| Rafael aberto | `main.py` e `ui.py` | Exibe alertas, permite ativar/desativar módulos e solicita confirmações | Disponível |
| Inicialização | Atalho em `shell:startup` criado por ação confirmada | Inicia o agente minimizado na sessão do usuário | Desligado |

## Gatilhos incluídos nesta etapa

| Gatilho | Fonte local | Resposta automática permitida | Ação que exige confirmação |
|---|---|---|---|
| Troca de rota ou interface de rede | Instantâneo de rotas e interfaces via `psutil` | Alerta local e registro mínimo | Bloquear tráfego, downloads ou interfaces |
| Portas e conexões locais | Instantâneo de sockets via `psutil` | Alerta sobre nova porta em escuta ou conexão não esperada | Criar regra de firewall, bloquear IP ou isolar a máquina |
| Novo processo | Diferença de processos; evento WMI quando a dependência opcional existir | Alerta sobre processo novo e metadados seguros | Suspender, encerrar ou liberar processo |
| Pico térmico | Telemetria já usada pelo Rafael, quando o driver disponibilizar uma leitura real | Alerta e sugestão de resfriamento | Mudar plano de energia, ventoinhas ou frequências |
| Área de transferência sensível | Evento do Windows quando disponível; comparação local sem logar o texto | Alerta; contador regressivo opcional | Limpar a área de transferência |
| Dispositivo USB | `WM_DEVICECHANGE` quando a dependência opcional existir | Alerta de chegada/remoção; dados públicos mínimos do dispositivo | Confiar, autorizar ou executar conteúdo do dispositivo |

## Limites técnicos explícitos

> A Sentinela não afirmará detectar uma “varredura de porta” somente com uma porta fechada, nem que um processo leu uma pasta específica somente por ter iniciado. Essas conclusões exigem auditoria de firewall, Sysmon ou auditoria de objetos do Windows, que não serão habilitados implicitamente.

O Windows normalmente não disponibiliza temperatura atual confiável por `Win32_TemperatureProbe`. O alerta térmico ficará como **indisponível** quando não houver driver ou provedor compatível; ele não inventará leituras. Controle de ventoinhas, overclock e underclock são dependentes do hardware e ficarão fora do modo automático.

## Áudio e microfone

O usuário autorizou mudanças controladas de áudio e microfone. Nesta etapa, porém, o pipeline PCM Live atual não será substituído. Recursos que abram a entrada de microfone, capturem loopback do sistema, mudem volume ou interrompam fala terão controles próprios, indicador visual de atividade e confirmação para ativação. O agente de inicialização não abrirá microfone nem capturará áudio sem esse comando.

## Consumo e reversão

O agente fará coletas por evento quando a API do Windows estiver disponível e, no restante, usará consultas leves com intervalo mínimo de 10 segundos e tempos de espera canceláveis. Cada módulo possui `start`, `stop` e `status`; o atalho de inicialização poderá ser removido por um único comando confirmado. Eventos são registrados localmente com conteúdo sensível mascarado e rotação limitada.
