# v133 — Confiabilidade da escuta

## Problemas tratados
- A captura do microfone estava condicionada a `ui.muted`, o que podia tornar o Rafael surdo quando apenas a saída de voz deveria estar silenciada.
- Não havia watchdog para um dispositivo/driver que parasse de entregar callbacks.
- Não havia diagnóstico simples do dispositivo de entrada usado.

## Alterações
- Captura do microfone ficou independente do mute da saída.
- Stream de entrada usa `latency="low"` mantendo `SEND_SAMPLE_RATE=16000` e `CHUNK_SIZE=512`.
- Dispositivo pode ser opcionalmente fixado por `microphone_device` no arquivo de configuração.
- Inventário do dispositivo é registrado na inicialização da sessão.
- Watchdog reabre o stream se o callback deixar de chegar por 2,5 s ou se nunca chegar nos primeiros 3 s.
- O watchdog usa backoff limitado e respeita o encerramento da sessão.

## Integridade
- Não foi alterado o formato PCM enviado ao Gemini.
- Não foi alterado o tamanho do bloco de áudio.
- Não foi alterada a taxa de amostragem de entrada.
- Não foi alterado o pipeline de reprodução.
