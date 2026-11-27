# Ferramentas

## Como uma tool call é executada

```text
LLM pede ferramenta ──► ToolExecutor.execute(call, caller)
  1. ferramenta existe no registry?                      não → INVALID (auditado)
  2. remove "confirmed"/"approved"/... (vira só pedido)
  3. valida schema Pydantic (extra=forbid)               falha → INVALID (sem ecoar entrada)
  4. precheck semântico (ex.: lembrete no passado)       falha → INVALID, antes de incomodar o humano
  5. PermissionPolicy                                    DENY → DENIED (auditado)
                                                         REQUIRE_APPROVAL → cria ApprovalRequest, PARA
  6. semáforo (max_concurrency) + timeout (cobre fila e execução)
  7. handler recebe ToolContext; read_only recebe banco com PRAGMA query_only
  8. auditoria tool.executed: status, duração, hash do payload, detalhes escalares

Humano aprova no dashboard ──► ApprovalService.approve(id, HumanPrincipal) → grant
                          ──► ToolExecutor.execute_approved(grant, principal)
  - carrega os argumentos ARMAZENADOS (exatamente o que o humano viu)
  - revalida schema + precheck + política (ferramenta desabilitada não roda)
  - consume(): uso único, hash do payload, expiração, sessão
  - executa (passos 6–8) e grava o resultado na ApprovalRequest
```

Status possíveis: `success`, `pending_approval`, `denied`, `invalid`, `error`, `timeout`.
Cancelamento propaga `CancelledError` e é auditado como `cancelled`.

## Catálogo do MVP

| Ferramenta | Efeito | Permissão | Aprovação (strict) | Timeout | Concorrência | Conteúdo não confiável |
|---|---|---|---|---|---|---|
| `get_system_status` | read_only | `system:read` | não | 5 s | 4 | não |
| `list_notes` | read_only | `notes:read` | não | 5 s | 4 | **sim** |
| `create_note` | local_write | `notes:write` | **sim** | 5 s | 2 | não |
| `list_reminders` | read_only | `reminders:read` | não | 5 s | 4 | **sim** |
| `create_reminder` | local_write | `reminders:write` | **sim** | 5 s | 2 | não |
| `list_files` | read_only | `files:read` | não | 10 s | 2 | **sim** |
| `list_memories` | read_only | `memory:read` | não | 5 s | 4 | **sim** |
| `remember` / `forget_memory` | local_write | `memory:write` | **sim** | 5 s | 2 | não |
| `list_programs` | read_only | `apps:read` | não | 40 s | 2 | **sim** |
| `open_program` | external_side_effect | `apps:launch` | **sim** | 40 s | 2 | não |
| `list_contacts` | read_only | `messages:read` | não | 5 s | 4 | não |
| `send_message` | external_side_effect | `messages:send` | **sim** | 30 s | 1 | não |
| `cancel_shutdown` | local_write | `system:power` | sim (strict) | 15 s | 1 | não |
| `trash_item` | destructive | `files:trash` | **reforçada** (`CONFIRMAR`) | 30 s | 1 | não |
| `shutdown_computer` | destructive | `system:power` | **reforçada** (`CONFIRMAR`) | 15 s | 1 | não |

**Aprovação reforçada**: para ações `destructive`, o `ApprovalService` só aprova com
`confirmation = "CONFIRMAR"`, digitado pelo humano no painel. Uma tentativa sem a
confirmação não muda o estado da aprovação.

**`prepare`**: as ações sensíveis validam contra o estado real (o arquivo existe? o contato
está cadastrado? o programa está no Menu Iniciar? a unidade tem Lixeira?) **antes** de criar a
aprovação, e de novo antes de executar. A prévia mostra o caminho, destinatário ou AppID reais.

Ferramentas marcadas "conteúdo não confiável" devolvem `untrusted=True`. A camada de chat
(Fase 3/4) deve embrulhar o resultado com `wrap_untrusted` e marcar o turno como
contaminado. A partir daí, no perfil `balanced`, escritas voltam a exigir aprovação.

### `get_system_status`
Sem parâmetros. Devolve versão, Python, SO, CPUs, tempo ativo, espaço livre no disco dos
dados e hora UTC. **Não** devolve usuário, hostname, caminhos do perfil nem variáveis de
ambiente.

### `create_note` / `list_notes`
- `create_note(title: 1–200, body: 0–10000)`. A prévia de aprovação mostra o título e o
  tamanho do conteúdo.
- `list_notes(query?: ≤100, limit: 1–50 = 20)`. A busca trata `%` e `_` como texto literal.
- Notas pertencem ao **usuário**, não à sessão de chat.

### `create_reminder` / `list_reminders`
- `create_reminder(text: 1–500, due_at: ISO-8601 com fuso)`. Precisa estar no futuro e no
  máximo 5 anos à frente. Isso é checado **antes** de pedir aprovação e de novo na execução:
  se o horário passar enquanto a aprovação espera, nada é criado.
- `list_reminders(include_done = false, limit: 1–50 = 20)`.
- O aviso de lembrete vencido vem na Fase 3 (`RemindersRepository.due` + evento WebSocket).

### `list_files`
- `list_files(root, path = "", limit: 1–200 = 100)`. `root` é o **nome** de uma pasta
  liberada em `RAFAEL_FILE_ROOTS`; `path` é relativo a ela.
- Só lista nomes, tipos (`dir`, `file`, `link`, `other`) e tamanhos. Nunca lê conteúdo.
- Links e junctions aparecem como `link` e não podem ser atravessados.
- Recusa absolutos, `..`, UNC, nomes reservados e raízes desconhecidas (`PathGuard`).
- A auditoria registra o caminho original e o resolvido.
- A pasta de dados do Rafael não pode estar dentro de uma raiz liberada (validado no start).

## Como adicionar uma ferramenta

1. Crie um modelo de entrada herdando de `ToolInput` (fechado, imutável).
2. Declare o handler com `@define_tool(...)` em `tools/builtins/<módulo>.py`, escolhendo
   `effect_class`, `permissions`, `data_access`, `timeout_seconds` e `max_concurrency`.
   Para escritas, forneça `preview` (o texto que o humano lê antes de aprovar).
3. Inclua a definição em `BUILTIN_TOOLS` (`tools/catalog.py`).
4. Escreva testes: caminho feliz, validação, política/aprovação e limites.

Se uma nova permissão for necessária, adicione-a a `KNOWN_PERMISSIONS` e documente aqui.
Ferramentas `external_side_effect` e `destructive` exigem `requires_approval=True`, e
`destructive` continua **negada** pelo executor no MVP.
