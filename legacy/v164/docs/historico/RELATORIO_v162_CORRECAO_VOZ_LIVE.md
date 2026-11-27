# Rafael v162 — Correção definitiva do Live/voz

## Diagnóstico

O Rafael estava usando `gemini-3.1-flash-live-preview`, mas o setup enviado na conexão adicionava opções que não são necessárias para o contrato mínimo do Gemini 3.1. O modelo é mais rígido que as gerações anteriores e erros WebSocket 1007 são conhecidos quando o payload Live não corresponde ao contrato suportado.

## Correções

1. Gemini 3.1 agora inicia pelo contrato `response_modalities=["AUDIO"]` + instrução do sistema.
2. `speech_config` com voz pré-selecionada fica reservado para o Gemini 2.5 Live.
3. VAD otimizado e `max_output_tokens` não são enviados no setup do Gemini 3.1.
4. O modelo ativo da sessão passou a ser armazenado em `_active_live_model`; o envio de texto/áudio usa o modelo real da conexão.
5. Se o Gemini 3.1 retornar 1007 na abertura da sessão, Rafael automaticamente tenta:
   `gemini-2.5-flash-native-audio-preview-12-2025`
6. O fallback preserva microfone, PCM 16 kHz e reprodução 24 kHz.
7. O contexto de retomada é limpo ao trocar de modelo para evitar reaproveitar um handle incompatível.
8. Não há loop infinito de 1007 entre 3.1 e 3.1.

## Por que 2.5 como fallback?

O Gemini 2.5 Flash Native Audio continua listado oficialmente pela Google como modelo Live, com entrada de áudio/vídeo/texto, saída de áudio/texto e function calling. O modelo 3.1 continua sendo a opção principal quando a sessão é aceita.

## Verificação local

- `py_compile main.py`: OK
- novos testes de voz: 4/4 OK
- microfone não foi alterado
- contratos PCM não foram alterados

## Observação

A causa final de um 1007 ainda pode ser específica da conta/API/endereço do serviço. Por isso a v162 não simplesmente esconde o erro: ela preserva o diagnóstico e tenta automaticamente o modelo de voz alternativo.
