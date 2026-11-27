# Rafael v150 — Escuta Dupla (Microfone + Áudio do PC)

Esta atualização mantém o pipeline físico do microfone e adiciona uma ponte de áudio do Windows por WASAPI loopback.

## O que mudou

- O Rafael pode ouvir simultaneamente:
  - sua voz pelo microfone;
  - chamadas/áudios reproduzidos pelo Windows;
  - navegador, YouTube, música, vídeos e jogos, desde que sejam reproduzidos no endpoint de saída capturado.
- O áudio de sistema é misturado ao microfone antes de ser enviado à sessão Live.
- O microfone permanece como fonte prioritária.
- O áudio do computador usa ganho reduzido e sofre ducking quando você fala, para melhorar a inteligibilidade.
- O loopback usa um buffer pequeno e limitado (~0,5 s) para evitar acúmulo de atraso e consumo desnecessário de RAM.
- A fila de áudio do sistema deixou de usar `asyncio.Queue` a partir de uma thread do PortAudio; agora usa um buffer thread-safe, eliminando uma condição de concorrência.
- O áudio não é salvo em disco.
- Iniciar/parar a captura continua exigindo confirmação explícita.

## Comandos

- `Rafael, ouça o áudio do computador.`
- `Rafael, ouça o que eu estou ouvindo.`
- `Rafael, ouça as chamadas do computador.`
- `Rafael, ouça o áudio dos vídeos.`
- `Rafael, ouça a música que está tocando.`
- `Rafael, pare de ouvir o áudio do computador.`

## Limite importante

A captura é feita no endpoint de reprodução selecionado pelo Windows. Portanto, ela não garante acesso a áudio que esteja sendo roteado para outro dispositivo/endpoint ou bloqueado por alguma política do sistema/aplicativo.

Por privacidade, use somente em chamadas e conteúdos nos quais você tenha autorização para processar o áudio.
