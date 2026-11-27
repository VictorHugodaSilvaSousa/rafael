# Rafael v105 — áudio do PC + Live + HUD

- Captura opcional do áudio do computador no Windows por WASAPI loopback, sem salvar arquivos.
- YouTube, navegador, música, vídeos e jogos entram como áudio ambiente do PC quando o modo é confirmado.
- Microfone tem prioridade sobre o áudio do PC para manter a fala do usuário responsiva.
- O áudio do próprio Rafael não é reenviado enquanto ele está falando, reduzindo eco/feedback.
- Gemini Live: pin de `google-genai>=2.18.1,<2.19` e `sounddevice>=0.5.5,<0.6`; diagnóstico de versão na inicialização.
- HUD: fundo e anel de glifos cacheados, menos gradientes/objetos por frame, fontes reutilizadas e detalhe adaptativo baseado no tempo de pintura.
- A captura do áudio do PC permanece opt-in e requer confirmação explícita; nenhum arquivo é gravado pela skill.

Fontes de compatibilidade consultadas em 23/08/2026: documentação oficial do Gemini Live e do modelo `gemini-3.1-flash-live-preview`, e documentação atual do python-sounddevice.
