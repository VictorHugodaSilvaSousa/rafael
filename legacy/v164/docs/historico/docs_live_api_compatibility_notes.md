# Notas de compatibilidade do Gemini Live

Fontes oficiais consultadas em 21 de agosto de 2026:

- https://ai.google.dev/gemini-api/docs/live-api/capabilities
- https://ai.google.dev/gemini-api/docs/live-api/session-management

## Descobertas relevantes

- O modelo `gemini-3.1-flash-live-preview` documenta `proactive_audio` na configuração de proatividade e `enable_affective_dialog` na configuração de sessão; ambos exigem a API `v1beta`.
- O áudio de entrada documentado continua sendo PCM little-endian de 16 bits, normalmente a 16 kHz; o áudio de saída é PCM a 24 kHz. O pipeline de áudio existente não deve ser modificado para avaliar essas opções.
- Sem compressão, sessões somente de áudio têm limite de 15 minutos e conexões individuais duram aproximadamente 10 minutos.
- `context_window_compression` pode usar janela deslizante para estender a duração de contexto; `session_resumption` depende de token de retomada fornecido pelo servidor e os tokens são válidos por até duas horas após o fim da sessão.
- Essas opções são de pré-visualização e devem permanecer desligadas por padrão no Rafael, pois o projeto já registrou rejeições Live 1007/1008. Qualquer falha de configuração deve recair para a configuração mínima atual, sem reconexão infinita e sem alterar áudio ou microfone.
