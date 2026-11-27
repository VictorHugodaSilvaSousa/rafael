# Rafael v58 — Correções de câmera e Gemini Live

## Correções

- A sentinela de webcam agora verifica OpenCV e captura um frame antes de anunciar o monitoramento como ativo.
- Falhas de OpenCV, câmera bloqueada ou dispositivo indisponível retornam `ok=false` e `running=false`, sem criar um worker falso.
- A ferramenta `screen_process` não confirma câmera/tela antes de uma captura real.
- Quando a captura falha, o estado de visão é liberado e o Rafael continua disponível em modo local de texto.
- O primeiro erro Live 1007 agora faz uma única tentativa de compatibilidade com transporte mínimo: sem catálogo de ferramentas, transcrições ou retomada de sessão.
- Se o payload mínimo também for rejeitado, a voz é pausada sem reconexão infinita e o diagnóstico diferencia essa situação.

## Contratos preservados

- O áudio PCM, o callback PortAudio, a fila, o prefill, o buffer e a latência não foram alterados.
- Transcrições e retomada de sessão continuam desligadas por padrão.
- A configuração persistente não é reescrita pelo fallback.
- O modo local de texto continua disponível quando OpenCV ou Gemini Live não estão disponíveis.
- Nenhuma dependência pesada é instalada automaticamente.

## Testes

- Suíte completa e auditorias devem ser executadas antes da distribuição.
- Foram adicionadas regressões para ausência de OpenCV na sentinela e configuração Live mínima.
