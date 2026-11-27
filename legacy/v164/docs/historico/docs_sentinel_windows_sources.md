# Fontes técnicas — Sentinela Local do Rafael

## Notificações de dispositivos

O Windows entrega a mensagem `WM_DEVICECHANGE` à janela do aplicativo quando a configuração de hardware muda. Os eventos `DBT_DEVICEARRIVAL` e `DBT_DEVICEREMOVECOMPLETE` identificam, respectivamente, a chegada e a remoção de um dispositivo ou mídia. Isso permite que o ouvinte de USB seja dirigido por evento, sem varredura contínua.

Fonte: [WM_DEVICECHANGE message — Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/devio/wm-devicechange).

## Alterações na área de transferência

A API `AddClipboardFormatListener` adiciona uma janela à lista de escuta do sistema. Quando o conteúdo muda, o Windows publica `WM_CLIPBOARDUPDATE` para essa janela. O monitor deve ler somente texto local no evento, comparar com padrões mínimos e jamais registrar o conteúdo sensível em logs.

Fonte: [AddClipboardFormatListener — Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-addclipboardformatlistener).

## Decisão de implementação

Os módulos USB e área de transferência usarão uma janela de mensagens separada, criada somente quando a Sentinela estiver explicitamente habilitada. A janela será destruída ao desligar o monitor. Nenhuma ação mutável ocorrerá como consequência direta desses eventos sem confirmação visível do usuário.

## Início de processos

`Win32_ProcessStartTrace` é uma classe de evento WMI que indica o início de um novo processo. Ela informa, entre outros metadados, ID do processo, processo pai, nome, sessão e horário. A Sentinela poderá usar esses metadados para abrir uma análise leve e avisar sobre novos processos, mas não consegue provar, somente por esse evento, que um processo leu determinada pasta. Essa alegação exigiria auditoria de objetos do Windows ou Sysmon, que não será ativada automaticamente.

Fonte: [Win32_ProcessStartTrace — Microsoft Learn](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/krnlprov/win32-processstarttrace).

## Temperatura

Embora `Win32_TemperatureProbe` represente sensores térmicos, a documentação da Microsoft informa que o campo de leitura atual não é preenchido nas implementações atuais de WMI. Por isso, a Sentinela só exibirá alertas térmicos reais quando uma fonte local compatível fornecer a telemetria. Sem esse suporte, ela mostrará diagnóstico indisponível em vez de inventar uma temperatura.

Fonte: [Win32_TemperatureProbe — Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-temperatureprobe).
