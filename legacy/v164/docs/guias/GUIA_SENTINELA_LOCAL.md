# Guia da Sentinela Local — Rafael v84

A **Sentinela Local** é um conjunto opcional de monitores defensivos para o PC do usuário. Ela nasce **desligada**, inclusive quando o pequeno agente de inicialização do Windows já estiver instalado. Isso mantém o Rafael leve e impede que qualquer monitor, câmera, áudio ou regra de rede seja iniciado sem o seu comando.

> A Sentinela detecta alterações e produz alertas locais. Ela **não presume ataque** a partir de uma porta ou processo novo, não lê o conteúdo de dispositivos USB e não bloqueia a rede automaticamente.

## Ativação e interrupção

Abra o Rafael e use o botão **◉ LOCAL SENTINEL** no menu rápido. O botão **ATIVAR ALERTAS** solicita confirmação e ativa o perfil padrão de monitores. Para parar tudo imediatamente, use o botão **PARAR** ou diga: **“Rafael, pare a Sentinela Local.”**

| Objetivo | Comando em português | Resultado |
|---|---|---|
| Consultar estado | “Rafael, qual o estado da Sentinela Local?” | Mostra monitores, intervalo e suporte local. |
| Ativar alertas | “Rafael, ative a Sentinela Local.” | Exige confirmação e ativa o perfil de alertas. |
| Parar tudo | “Rafael, pare a Sentinela Local.” | Exige confirmação e encerra todos os monitores. |
| Ver alertas | “Rafael, mostre os últimos alertas da Sentinela.” | Exibe o histórico local mascarado. |
| Ajustar intervalo | “Rafael, defina a verificação da Sentinela para 30 segundos.” | Exige confirmação; aceita de 10 a 300 segundos. |
| Diagnóstico de áudio | “Rafael, diagnostique os dispositivos de áudio.” | Consulta dispositivos; não grava nem transmite áudio. |

## Iniciar com o Windows

No painel da Sentinela, selecione **INSTALAR NA INICIALIZAÇÃO DO WINDOWS** e confirme. O Rafael criará um lançador apenas na pasta de inicialização do seu próprio usuário do Windows. Ele não instala serviço, não altera o Registro e não exige acesso de administrador.

Para os eventos nativos de USB, tela/energia e área de transferência, execute uma vez o arquivo **`instalar_sentinela_windows.bat`** da pasta do Rafael e confirme a instalação do suporte opcional. Esse instalador não ativa monitores; ele apenas adiciona a dependência local necessária para os eventos do Windows.

O agente permanece em espera leve, verificando a configuração a cada dois segundos. Depois que você ativar a Sentinela, ele assume o monitoramento quando o Rafael estiver fechado. Se você a desativar, o agente volta ao estado de espera e todos os monitores param.

| Gatilho | O que o Rafael verifica | Resposta automática permitida | Ações que continuam confirmadas |
|---|---|---|---|
| Alteração de rota/rede | Interface e gateway local | Alerta para revisar possível uso de dados móveis. | Bloqueio de rede ou downloads não é automático. |
| Porta local nova | Novas portas em escuta no PC | Alerta consultivo. | Bloquear ou desbloquear IP no firewall. |
| Processo novo | Diferença entre processos locais observados | Alerta consultivo com dados mascarados. | Suspender ou encerrar um processo. |
| Temperatura | Apenas leituras realmente disponíveis no computador | Alerta sobre temperatura elevada. | Trocar plano de energia. Não controla ventoinhas. |
| Área de transferência | Padrões sensíveis quando o monitor correspondente estiver disponível | Alerta e prazo sugerido para limpeza. | Limpar a área de transferência. |
| USB, tela e energia | Eventos nativos compatíveis do Windows | Registro de inserção/remoção ou mudança relevante. | Nenhuma modificação automática. |
| Áudio e microfone | Diagnóstico de dispositivos, sem captura de som | Registro de alteração de dispositivo. | O Rafael não abre o microfone nem muda o PCM pela Sentinela. |
| Watchdog | Sinais básicos de disponibilidade do Rafael | Registro consultivo de recuperação. | Reinícios e mudanças de configuração não são automáticos. |

As notificações faladas e visuais dentro do Rafael são emitidas quando a interface do assistente está aberta. Quando ele estiver fechado, o agente preserva os alertas no histórico local para consulta posterior; esta versão não cria uma gravação de áudio, não faz captura em segundo plano e não envia telemetria pela rede.

## Ações protegidas por confirmação

Os comandos seguintes exigem confirmação **no momento da ação**, mesmo que a Sentinela já esteja ligada.

| Ação | Exemplo de solicitação | Proteção aplicada |
|---|---|---|
| Bloquear IP | “Rafael, bloqueie o IP 192.168.1.24.” | Valida um único IPv4/IPv6 e cria uma regra específica do Firewall do Windows. |
| Suspender processo | “Rafael, suspenda o processo 1234.” | Mostra processo escolhido; não permite alterar o próprio Rafael nem processos críticos. |
| Encerrar processo | “Rafael, encerre o processo 1234.” | Exige confirmação e envia só o sinal de encerramento. |
| Limpar área de transferência | “Rafael, limpe a área de transferência.” | Só limpa após confirmação. A limpeza automática fica bloqueada. |
| Economia térmica | “Rafael, ative economia de energia térmica.” | Usa apenas o plano de energia do Windows; não promete controlar ventoinhas ou clock da GPU. |
| Instalar/remover inicialização | Use o painel da Sentinela. | Cria ou remove somente o lançador no perfil do usuário. |

## Limites importantes

O Windows oferece eventos de dispositivos e área de transferência adequados para monitores reativos, evitando consultas pesadas [1] [2]. Já o início de processo pode ser observado por fontes de rastreamento do sistema, mas **não prova** que o processo acessou uma pasta particular; por isso a Sentinela trata esse sinal apenas como alerta e nunca o intercepta automaticamente [3]. A classe padrão de temperatura do Windows também pode não refletir CPU/GPU em muitas máquinas, então o Rafael só apresenta temperatura real quando uma fonte compatível estiver disponível [4].

Para reduzir falsos positivos e preservar desempenho, não use a Sentinela como substituto de antivírus, Firewall do Windows ou rotina de backup. Mantenha o intervalo padrão ou aumente-o em computadores mais fracos.

## Referências

[1]: https://learn.microsoft.com/en-us/windows/win32/devio/wm-devicechange "WM_DEVICECHANGE — Microsoft Learn"
[2]: https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-addclipboardformatlistener "AddClipboardFormatListener — Microsoft Learn"
[3]: https://learn.microsoft.com/en-us/previous-versions/windows/desktop/krnlprov/win32-processstarttrace "Win32_ProcessStartTrace — Microsoft Learn"
[4]: https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-temperatureprobe "Win32_TemperatureProbe — Microsoft Learn"
