# Arquitetura

## Visão geral (alvo do MVP)

```text
Navegador (dashboard) ──HTTP/WS──► api/  (auth, sessão, CSRF, rate limit, correlation ID)
                                     │
                                     ▼
                              ChatService (um turno)
                               │                    │
                               ▼                    ▼
                         llm/router ──► provider   tools/executor
                         (mock | openai-compat)     │ 1. strip de autoaprovação
                                                    │ 2. schema (Pydantic, extra=forbid)
                                                    │ 3. PermissionPolicy → allow / approval / deny
                                                    │ 4. ApprovalService (se necessário; para aqui)
                                                    │ 5. timeout + semáforo por ferramenta
                                                    │ 6. AuditLog (sempre)
                                                    ▼
                                        storage/Database (SQLite, WAL, 1 thread)
```

## Pacotes

| Pacote | Responsabilidade | Fase |
|---|---|---|
| `config/` | `Settings` (env/.env), perfis de permissão, primitivas de token | 1 |
| `core/` | erros, `Result`, relógio injetável, logging estruturado, lifecycle, supervisor | 1 |
| `security/` | redação, `PathGuard`, conteúdo não confiável, sessões/login, rate limit | 1 |
| `storage/` | `Database` (thread única), migrações SQL versionadas com checksum | 1 |
| `tools/` | `ToolSpec`, política, aprovações, auditoria; registry/executor/builtins na Fase 2 | 1–2 |
| `plugins/` | apenas o modelo do manifesto (nenhum código de plugin é carregado) | 1 |
| `api/` | FastAPI: middleware de segurança, auth (cookie + CSRF), rotas, WebSocket, erros | 3 |
| `dashboard/static/` | painel em HTML/CSS/JS puros (status, chat, ferramentas, aprovações, auditoria) | 3 |
| `services/` | `ChatService` (um turno) e `ReminderScheduler` (tarefa supervisionada) | 3 |
| `core/events.py`, `core/metrics.py` | EventBus por usuário com fila limitada; métricas em memória | 3 |
| `llm/` | interface + provider mock (Fase 3); OpenAI-compatible, router, retry, fallback (Fase 4) | 3–4 |
| `memory/` | memória opcional, retenção, exportação | 5 |
| `voice/`, `browser/` | apenas interfaces, até as fases 6–7 | 6–7 |

`security/` não estava na árvore original; foi criado porque essas peças são compartilhadas
por `api/`, `tools/` e `llm/`, e porque concentrá-las facilita a revisão.

## Composição e ciclo de vida

`bootstrap.build_context(settings)` cria todos os serviços num `AppContext` imutável (sem
singletons/estado global de usuário) e registra os componentes no `Lifecycle`:

1. `Database`: abre a conexão na thread dedicada
2. `migrations`: aplica migrações pendentes
3. `TaskSupervisor`: passa a aceitar tarefas de fundo
4. `ReminderScheduler`: agenda a tarefa supervisionada que avisa sobre lembretes vencidos

O `stop` percorre a ordem inversa: cancela tarefas, fecha a conexão e encerra a thread do
banco. Se um `start` falha, os componentes já iniciados são parados e o erro é relançado.
No servidor, o `lifespan` do FastAPI é exatamente esse `Lifecycle`.

## Requisição HTTP

```text
TrustedHostMiddleware (Host na allowlist, senão 400)
  └─ security_middleware: correlation ID → rate limit (/api) → Origin (escritas)
       └─ rota: current_principal (cookie) → csrf_principal (escritas) → serviço
            └─ resposta + CSP/X-Frame-Options/no-store + log (template da rota, sem query)
```

## Turno de chat

```text
POST /api/chat → ChatService.handle (lock por sessão)
  mensagens = [SYSTEM_PROMPT constante, histórico, usuário]
  repetir até chat_max_steps:
     provider.complete(mensagens, specs)  (timeout)
     sem tool calls → resposta final
     para cada tool call (máx. 4): ToolExecutor.execute(...)
        resultado não confiável → wrap_untrusted + turno contaminado
        evento no EventBus (approval.created / tool.executed)
  resposta = texto + tool_calls com status reais do executor
```

## Persistência

Uma conexão SQLite vive numa única thread (`ThreadPoolExecutor(max_workers=1)`, não-daemon).
Toda escrita usa `Database.transaction(fn)` → `BEGIN IMMEDIATE … COMMIT`, com rollback em
qualquer exceção. Operações que precisam registrar um *estado de falha* (ex.: marcar uma
aprovação como expirada) devolvem `Err(...)` em vez de lançar, para que a transação faça commit
desse estado e o erro seja lançado depois.

Tabelas (migração `0001`): `auth_credentials`, `sessions`, `approval_requests`, `audit_log`
(append-only via trigger).
