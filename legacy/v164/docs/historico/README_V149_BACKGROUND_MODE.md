# Rafael v149 — Modo Segundo Plano de Baixo Consumo

## Comandos

- `Rafael, fique em segundo plano`
- `Rafael, ative o modo segundo plano`
- `Rafael, desative o modo segundo plano`
- `Rafael, abra o Rafael`
- `Rafael, qual o status do modo segundo plano?`

## Comportamento

Quando ativado, a janela principal é ocultada, as atualizações visuais contínuas são pausadas e o processo recebe prioridade **Below Normal** no Windows. O áudio, microfone, sessão Live e comandos de voz não são desligados nem reconfigurados.

As rotinas opcionais de telemetria/proatividade/automação passam a trabalhar com intervalos maiores enquanto o modo estiver ativo. Isso reduz atividade de CPU e elimina a maior parte do custo de renderização da HUD.

## Segurança

O modo não encerra processos, não limpa memória de forma forçada e não altera buffers PCM. O objetivo é reduzir trabalho contínuo, não realizar otimizações agressivas que possam comprometer estabilidade.

## Retorno

O Rafael cria/mostra um ícone na bandeja do sistema. Clique no ícone ou use voz para restaurar a interface.
