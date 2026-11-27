# Rafael v142

## Correções

- Backend local agora usa defaults Ollama mesmo com config ausente/incompleta.
- Comandos locais de volume são executados sem depender do Gemini Live ou de LLM local.
- `start_mark.bat` cria `config/api_keys.json` sem interromper o primeiro uso.
- Chave Gemini continua opcional para modo texto local; a voz Live exige uma chave válida.
- Mantido o pipeline PCM/microfone inalterado.

## Diagnóstico do erro v141
A mensagem "Gemini Live está sem chave" não é o mesmo que erro de microfone: o arquivo `api_keys.json` não continha uma chave utilizável. Em seguida, o fallback local também falhava porque o runtime considerava o backend local não configurado.
