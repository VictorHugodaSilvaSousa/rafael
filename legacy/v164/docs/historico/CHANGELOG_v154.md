# v154 — Arquitetura de voz, ações e handoff

- STT incremental com `yield`.
- LLM expõe chunks no streaming atual.
- TTS inicia por chunk/sentença em API dedicada.
- Registry dinâmico lazy e opt-in.
- BaseAction com isolamento e timeout.
- WebSocket `/ws/state` para handoff mobile.
- Handoff com escrita atômica e estado local.
- Pipeline de microfone/Gemini preservado.
