# RELATÓRIO TÉCNICO v63 — Otimização segura do Rafael

## 1. Resumo executivo

A revisão v63 foi realizada com prioridade para computadores fracos e com uma regra de segurança não negociável: **não modificar o áudio nem o microfone**, pois esse caminho já está funcionando corretamente para o usuário. As alterações ficaram restritas à interface Qt, às sondagens informativas de recursos e ao armazenamento de dados cosméticos da sessão.

> O áudio PCM, a captura do microfone e as filas de transporte permanecem no desenho estável da base `rafaelsemtravar`.

## 2. Escopo analisado

Foram revisados o núcleo `main.py`, a interface `ui.py`, a política de recursos, o carregamento de workers opcionais, os testes de regressão, os limites de memória e os dois auditores independentes do projeto. O objetivo foi encontrar trabalho contínuo que não fosse necessário para escutar, processar ou reproduzir voz.

| Componente | Situação após a revisão |
|---|---|
| Entrada PCM do microfone | Preservada |
| Callback de captura | Preservado |
| Fila de entrada do Live | Preservada |
| Saída PCM para PortAudio | Preservada |
| Callback de reprodução | Preservado |
| HUD e animações | Reduzidos no modo essencial |
| Métricas de CPU/RAM | Reaproveitam snapshots muito próximos |
| GPU e temperatura | Consultadas mais espaçadamente em Lite/Ultra Lite |
| Histórico visual | Limitado a 500 blocos |
| Histórico de sessão | Limitado aos 80 turnos recentes |
| Workers opcionais | Continuam desligados por padrão |

## 3. Otimizações implementadas

### 3.1 Interface e HUD

No modo essencial, a animação visual não tenta atualizar a tela em alta frequência. O intervalo mínimo passou para 300 ms em repouso e para 180 ms durante a fala. Essa mudança reduz repaints e o trabalho do thread Qt, mas não altera o relógio de áudio, o callback do PortAudio ou a entrega dos blocos PCM.

A política visual também passou a comparar o intervalo anterior com o novo intervalo antes de reiniciar um `QTimer`. Quando o sistema entra em estado crítico, a HUD pode ser pausada; quando os recursos voltam ao normal, o timer é reiniciado corretamente. Esse ajuste remove trabalho repetido e corrige uma falha em que a HUD poderia permanecer parada depois da recuperação.

### 3.2 Métricas e sensores

A coleta de métricas recebeu um pequeno cache temporal. Se uma segunda solicitação ocorrer menos de 0,75 segundo após a anterior, o Rafael reaproveita os valores existentes em vez de consultar o `psutil` novamente. Isso protege contra chamadas redundantes durante eventos de inicialização ou mudanças de política.

As leituras de GPU e temperatura são informativas e potencialmente mais caras por envolverem drivers, WMI ou NVML. No perfil Ultra Lite elas ocorrem a cada 16 amostras; no Lite, a cada 10; e no perfil equilibrado, no ritmo original. A inicialização da biblioteca NVML também fica em cache durante o processo.

### 3.3 Memória da interface e da sessão

O campo visual de logs agora limita o documento a 500 blocos. A fila de animação cosmética limita mensagens pendentes a 64, preservando as mais recentes quando ocorre uma rajada de eventos. Como o histórico de sessão também poderia crescer durante um uso prolongado, ele mantém somente os 80 turnos mais recentes antes do resumo.

Esses limites afetam apenas histórico e efeitos visuais. Eles não descartam blocos de áudio, não reduzem a fila PCM e não alteram a captura do microfone.

## 4. Contratos de áudio e microfone protegidos

A validação AST confirmou os valores abaixo diretamente no código:

| Constante | Valor confirmado |
|---|---:|
| `CHUNK_SIZE` | 512 |
| `PLAYBACK_BLOCK_SIZE` | 2048 |
| `PLAYBACK_QUEUE_MAX` | 64 |
| `PLAYBACK_PREFILL_BYTES` | 24.000 |
| `PLAYBACK_BUFFER_BYTES` | 144.000 |

Também foi confirmado que o código não contém o padrão proibido `to_thread(stream.write`, evitando deslocar a escrita do callback para uma tarefa assíncrona. Nenhuma alteração foi feita em `sounddevice`, na normalização de PCM, em `_enqueue_mic_chunk`, em `_send_realtime`, em `_play_audio` ou na configuração de latência do dispositivo.

## 5. Validação executada

A compilação com `python -m compileall -q .` foi aprovada. A suíte completa foi executada com `QT_QPA_PLATFORM=offscreen PYTHONPATH=. python -m pytest -q` e terminou com **318 testes aprovados**.

A auditoria independente de segurança terminou com `STATIC_AUDIT_OK files=127`. A auditoria do catálogo terminou com `CATALOG_AUDIT_OK declared=63 handled=64`. Os testes também cobrem o limite do histórico de sessão e os guardas de memória do log visual.

## 6. Como verificar no computador do usuário

Durante o uso normal, observe no HUD os indicadores `CPU` e `R:CPU`, que representam respectivamente o uso geral e o uso do processo Rafael. Para testar a versão revisada sem alterar configuração, inicie normalmente pelo `start_mark.bat` ou pelo `Rafael_Manager.bat start` e use comandos de texto e voz por alguns minutos.

O resultado pode variar conforme o driver de áudio, a resolução da interface, o antivírus e outros programas abertos. Por isso, o relatório não promete um percentual artificial de redução; ele registra as proteções implementadas e os testes que comprovam que o caminho de áudio não foi alterado.

## 7. Riscos e decisões conservadoras

Não foram removidas funcionalidades essenciais. Câmera, reconhecimento facial, criação de sites e aplicativos, planilhas e outras ferramentas continuam carregadas sob demanda ou protegidas por confirmação. O modo Ultra Lite continua sendo uma escolha de desempenho, e os workers contínuos permanecem desligados por padrão.
