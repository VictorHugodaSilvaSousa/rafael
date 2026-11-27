# Rafael v154 — Core Streaming + Registry + Mobile Handoff

## Alterações
- STT com APIs `transcribe_stream()` para Vosk e Whisper em janelas limitadas.
- LLM streaming passa a emitir eventos `chunk` além dos eventos `sentence` existentes.
- TTS ganhou `stream_text_to_tts()` para consumir os chunks sem esperar a resposta inteira.
- Registry dinâmico opt-in em `core/action_registry.py` com `@register_action(...)` e descoberta tardia.
- `BaseAction`/`ActionContext`/`ActionResult` em `core/action_runtime.py` para isolamento de exceções e timeout.
- Canal WebSocket `/ws/state` para handoff de estado com o app mobile, usando a autenticação já existente do dashboard.
- Handoff local em `memory/mobile_handoff.json`, com escrita atômica.

## Compatibilidade
O pipeline PCM/microfone existente não foi reescrito. As APIs novas são aditivas e opt-in.

## Limites
A captura/transmissão de dados móveis permanece subordinada ao token já usado pelo dashboard. Não há abertura de uma nova porta nem autenticação paralela.

## Migração de ações
O registry dinâmico é opt-in: módulos existentes não foram autoencapsulados em massa para preservar compatibilidade. Novos módulos podem usar `@register_action("nome")`; falhas passam pelo `ActionResult` quando executadas pelo runtime seguro.
