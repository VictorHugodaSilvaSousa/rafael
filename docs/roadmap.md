# Roadmap

| Fase | Conteúdo | Estado |
|---|---|---|
| 0 | Planejamento, arquitetura, decisões, riscos | concluída |
| 1 | Fundação: config, logging/redação, erros, Result, lifecycle, supervisor, SQLite + migrações, ToolSpec, política, ApprovalRequest, auditoria, sessões/login, rate limit, PathGuard, fronteira de conteúdo não confiável, manifesto de plugin, CI local | concluída |
| 2 | Registry, executor (schema → política → aprovação → timeout/semáforo → auditoria), ferramentas `get_system_status`, `create_note`, `list_notes`, `create_reminder`, `list_reminders`, `list_files` | concluída |
| 3 | FastAPI, `/api/chat`, WebSocket, rotas de aprovação, login/logout com cookie + CSRF, dashboard, `/health` e `/ready`, `rafael dev`, instalador | concluída |
| 4 | Conversa livre: provider OpenAI-compatible/Ollama, router, fallback, timeout, retry limitado, contexto de data/hora | concluída |
| 5 | Memória opcional: persistência, retenção, exportação, exclusão, privacidade, injeção limitada; histórico de chat persistente | concluída |
| 5b | Ações sensíveis (sempre com aprovação humana + auditoria): mover para a Lixeira (só em pastas liberadas), desligar/reiniciar com contagem cancelável, abrir programas instalados (descobertos no Menu Iniciar, sem argumentos do modelo), enviar mensagens por e-mail, Telegram e Discord para contatos cadastrados | concluída |
| 6 | Voz **local**: STT com `faster-whisper`/`vosk` e palavra de ativação (reaproveitados do v164), TTS via VoiceStudio (perfis clonados pelo usuário) com `kokoro` como alternativa; fila limitada, backpressure, cancelamento, indicador visual de microfone. Feito: apertar-para-falar no painel, faster-whisper local, voz do Windows e cliente VoiceStudio. Pendente: palavra de ativação | concluída (exceto palavra de ativação) |
| M | Migração do v164 (`legacy/v164`) para o núcleo, em ondas (ver abaixo) | em andamento |
| 7 | Browser control, companion Android, HTTPS/WSS, pairing por QR | pendente |

## Migração do v164

O v164 foi copiado para `legacy/v164` (2026-10-23) e continua rodando sozinho. Cada função
é **reescrita** no núcleo (não copiada), passando por schema, política, aprovação, auditoria
e testes; depois ela é removida do legado. O v164 usava o Gemini (nuvem); o núcleo usa só
modelos locais (decisão do dono), então as funções que dependem do Gemini são adaptadas.

Ondas propostas (a ordem pode mudar conforme o uso):

1. **Voz local** (Fase 6): `core/stt.py`, `core/tts.py`, `core/wake_word.py`.
2. **Uso diário:** `quick_notepad`, `reminder`, `daily_planner`, `morning_mode`, `weather_report`,
   `web_search`, `open_app` (já coberto por `open_program`), `send_message` (já coberto).
3. **Arquivos e documentos:** `file_controller`, `file_converter`, `file_processor`,
   `document_workspace`, `spreadsheet_pipeline`, `report_builder`.
4. **Estudo/NEAD:** `student_*`, `nead_*`, `academic_workspace`, `study_coach`.
5. **Monitoramento e segurança local:** `system_monitor`, `resource_telemetry`,
   `power_monitor`, `local_sentinel`, `security_*`, `usb_event_security`.
6. **Jogos e mídia:** `game_*`, `minecraft_studio`, `media_*`, `youtube_video`.
7. **Avaliar caso a caso** (alto risco, exigem desenho próprio): `computer_control`,
   `browser_control`, `windows_autopilot`, `bluetooth_control`, `wifi_sensing`,
   `face_registry`, `system_audio_capture`, `plugin_loader`, `dev_agent`, `super_agent`.

## Continua proibido (decisão de segurança)

- shell/terminal genérico (`run_command`) e execução de comandos vindos do modelo;
- compras e pagamentos;
- exclusão permanente de arquivos (só Lixeira);
- passar argumentos/caminhos arbitrários ao abrir programas;
- enviar mensagens para endereços que não estejam na lista de contatos;
- execução automática de plugins; instalação de pacotes em runtime.

## Limitações conhecidas

Ver a seção "Limitações conhecidas" em [security.md](security.md).
