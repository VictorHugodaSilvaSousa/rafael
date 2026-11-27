# Segurança do Rafael

## Princípio central

**O LLM é um componente não confiável que sugere ações. Ele nunca é uma autoridade que
as executa.** Tudo que o modelo produz (texto, tool calls, argumentos, campos como
`"confirmed": true`) é tratado como entrada não confiável, do mesmo jeito que uma requisição
vinda da internet.

## Fronteiras de confiança

```text
 ┌───────────── confiável ─────────────┐   ┌──────── não confiável ────────┐
 │ código do Rafael (specs, política)  │   │ saída do LLM                  │
 │ humano autenticado (HumanPrincipal) │   │ arquivos, notas, memória      │
 │ configuração local (.env, settings) │   │ resultados de ferramentas     │
 └─────────────────────────────────────┘   │ páginas web, plugins (futuro) │
                                           └───────────────────────────────┘
```

| Fronteira | Controle | Onde |
|---|---|---|
| LLM → ferramenta | strip de campos de autoaprovação, schema fechado, política, aprovação | `tools/approvals.py`, `tools/schemas.py`, `tools/permissions.py` |
| Humano → aprovação | apenas `HumanPrincipal`, que só o `SessionService.authenticate` emite | `security/sessions.py` |
| Dados recuperados → prompt | `wrap_untrusted` com delimitador aleatório; contaminação do turno | `security/untrusted.py` |
| Ferramenta → disco | `PathGuard`: raiz nomeada, caminho relativo, sem `..`/links/aliases | `security/paths.py` |
| Processo → SO | nenhum subprocesso/shell em `src/` (banido no lint + guarda nos testes) | `pyproject.toml`, `tests/conftest.py` |
| Rede → API | loopback por padrão; LAN exige opt-in + TLS; sem fallback HTTP | `config/settings.py` |
| Tudo → logs | redator central em todo log (structlog e stdlib); tracebacks sem variáveis locais | `security/redaction.py`, `core/logging.py` |

## Modelo de ameaça (Fase 1)

| # | Ameaça | Controle implementado | Teste |
|---|---|---|---|
| T1 | Segredos em código, `.env`, logs, erros, URLs | `.env` no `.gitignore`; só `.env.example`; `SecretStr`; redator por chave, por padrão e por valor conhecido; `load_settings` sem `input_value`; scanner de segredos no `check` | `tests/security/test_secrets_in_logs.py`, `tests/unit/test_settings.py` |
| T2 | Execução arbitrária de comandos | Não existe ferramenta de shell. `subprocess`, `os.system`, `os.popen`, `os.startfile`, `asyncio.create_subprocess_*` banidos em `src/` (ruff TID251 + bandit). Os testes rodam com guarda que faz qualquer criação de processo falhar | `tests/security/test_no_process_execution.py` |
| T3 | Confiança indevida no modelo (`confirmed: true`) | Campos de autoaprovação removidos e registrados como *pedido*; specs não podem declará-los; execução exige grant de uso único emitido a um `HumanPrincipal` | `tests/integration/test_approvals.py` |
| T4 | Prompt injection | Dados recuperados embrulhados com nonce; marcadores neutralizados; contaminação força aprovação para escrita; texto recuperado não altera política | `tests/security/test_prompt_injection.py` |
| T5 | Dashboard exposto/credencial fraca | Bind em loopback; LAN exige flag + TLS; sem credencial padrão; segredo aleatório de 256 bits, só o hash em disco; sessões com expiração, logout, revogação; CSRF; rate limiter | `tests/unit/test_settings.py`, `tests/integration/test_sessions.py`, `tests/unit/test_ratelimit.py` |
| T6 | Controle de acesso mal definido | `ToolSpec` declara efeito, permissões, dados, timeout, concorrência e acesso sem sessão; invariantes validadas na construção. Ferramentas `read_only` recebem banco em `query_only` | `tests/unit/test_tool_spec.py`, `tests/unit/test_permissions.py`, `tests/integration/test_executor.py` |
| T7 | Vazamento de dados em logs | Auditoria separada, só com IDs/hashes; redator mascara e-mails/tokens; texto longo truncado; `log_message_content=false` | `tests/unit/test_redaction.py`, `tests/unit/test_logging.py` |
| T8 | Corrupção de estado | SQLite em WAL, `synchronous=FULL`, uma thread escritora, `BEGIN IMMEDIATE`, rollback em erro, migrações transacionais com checksum | `tests/integration/test_database.py` |
| T9 | Dependências comprometidas | Faixas no `pyproject`, versões exatas + hashes em `requirements/*.lock`, `pip-audit` no `check`, nenhuma instalação em runtime | `scripts/tasks.py audit` |
| T10 | Plugins sem isolamento | Nenhum loader; `importlib.import_module` banido; manifesto exige origem local, hash, permissões conhecidas e deps fixadas | `tests/contract/test_plugin_manifest.py` |
| T11 | Vazamento entre sessões | Aprovação vinculada a sessão e usuário; consumo por outra sessão falha; sem estado global de usuário (`AppContext`) | `tests/integration/test_approvals.py`, `tests/integration/test_sessions.py` |
| T13 | DNS rebinding / API local acessada por site malicioso | Allowlist de `Host` (400 para outros); `Origin` estrangeira recusada em escritas (403); cookies `SameSite=Strict` | `tests/security/test_api_security.py` |
| T14 | Cross-site WebSocket hijacking | `Origin` conferida antes do handshake; sessão via cookie; heartbeat revalida a sessão | `tests/security/test_api_security.py` |
| T15 | XSS no dashboard via conteúdo não confiável (títulos de nota, nomes de arquivo) | Todo dado entra no DOM por `textContent`; CSP sem `unsafe-inline`; sem `/docs` | revisão de `dashboard/static/app.js`; CSP testada em `tests/integration/test_api.py` |
| T16 | Força bruta no login / abuso da API | Rate limit de login (5/min por IP) e da API (120/min por IP); segredo de 256 bits | `tests/security/test_api_security.py` |
| T17 | Vazamento via provider de LLM (texto puro na rede, redirect, chave em URL/log, resposta gigante) | URL fora do loopback exige HTTPS; credencial/query na URL recusadas; sem seguir redirects; chave só no cabeçalho e registrada no redator; corpo de erro nunca ecoado; resposta ≤ 2 MiB | `tests/contract/test_openai_compatible.py` |
| T18 | Saída malformada do modelo (JSON inválido, tool calls demais) | Argumentos inválidos viram marcador rejeitado pelo schema; máximo de 8 tool calls por resposta e 4 executadas por passo | `tests/contract/test_openai_compatible.py`, `tests/integration/test_chat_service.py` |
| T19 | Memória pessoal vazando para o modelo/remoto | Desligada por padrão; sem `allow_remote` nada vai a provider fora do PC; ferramentas de memória só oferecidas quando permitido e executor recusa as não oferecidas; injeção limitada e embrulhada | `tests/integration/test_memory.py` |
| T20 | Memória "envenenada" por prompt injection / segredos guardados | Escrita pelo modelo exige aprovação humana; sanitização recusa segredos antes de pedir aprovação; conteúdo sempre entra como dado não confiável | `tests/unit/test_memory_privacy.py`, `tests/integration/test_memory.py` |
| T21 | Modelo abrindo/rodando o que quiser | Só programas descobertos no Menu Iniciar, por nome exato, sem argumentos; schema fechado; aprovação a cada abertura; lint restringe `subprocess`/`startfile` a um módulo | `tests/integration/test_sensitive_actions.py` |
| T22 | Perda de arquivos | Só Lixeira (recuperável), só em pastas liberadas, nunca a raiz, recusa unidades sem Lixeira; aprovação reforçada; revalida antes de executar | `tests/integration/test_sensitive_actions.py`, verificação real no Windows |
| T23 | Desligamento indevido | Aprovação reforçada; contagem cancelável; botão de cancelar no painel | `tests/security/test_system_api.py` |
| T24 | Mensagens indevidas/spam/vazamento de credenciais | Só contatos cadastrados; prévia com destinatário real e texto completo; 20/h; sem retry; assunto sem quebra de linha; Discord sem menções; segredos no redator, nunca em erros | `tests/integration/test_sensitive_actions.py` |
| T25 | Captura de áudio sem consentimento | Microfone só pelo navegador, só com o botão pressionado (permissão + indicador do navegador); `Permissions-Policy: microphone=(self)`; nenhum código de captura de áudio do SO no núcleo | `tests/integration/test_voice.py` |
| T26 | Abuso do canal de voz (áudio enorme, flood, sessão revogada) | Fala ≤ 30 s, quadro ≤ 64 KiB, um turno por vez (`busy`), 20 falas/min, sessão revalidada a cada fala, turno cancelado ao desconectar | `tests/integration/test_voice.py` |
| T27 | Fala virando atalho para ações | A transcrição vira mensagem de chat comum: mesmas aprovações (reforçadas para destrutivas), auditoria e memória | `tests/integration/test_voice.py` |
| T28 | v164: modelo se auto-confirmando (desligar, limpar AppData, enviar mensagem, digitar/clicar) | Portão `core/human_approval.py` antes de toda ferramenta do v164: flag de confirmação só passa com clique humano em "Aprovar" (padrão Negar, expira negando); falha fechada sem UI | `legacy/v164/tests/test_human_approval.py` |
| T29 | v164: chave do Gemini legível em `config/api_keys.json` (backup, cópia de pasta, outro programa) | Chave no Gerenciador de Credenciais do Windows; arquivo fica vazio após migração conferida | `legacy/v164/tests/test_secret_store.py` |
| T12 | Erros permissivos | Exceções próprias (validação, autorização, timeout, externo, storage); `BLE001` no lint; mensagem pública separada do detalhe interno; transações com rollback | `tests/unit/test_errors_result.py`, `tests/unit/test_lifecycle.py` |

## Política de aprovação

| Classe | strict (padrão) | balanced |
|---|---|---|
| `read_only` | permitido* | permitido* |
| `local_write` | aprovação | permitido*, mas aprovação se o turno estiver contaminado |
| `external_side_effect` | aprovação | aprovação |
| `destructive` | **negado no MVP** | **negado no MVP** |

\* exceto se a spec exigir aprovação; a política nunca rebaixa uma exigência.

Uma aprovação é: **de uso único** (transição atômica `approved → consumed`), **vinculada ao
payload** (SHA-256 do JSON canônico `{tool, version, arguments}`), **expirável** (padrão 300 s),
**vinculada à sessão e ao usuário** de origem e **auditada** na mesma transação da mudança
de estado.

## Limitações conhecidas

- **Windows e permissões de arquivo**: `chmod 0600/0700` não tem efeito real no Windows. O
  diretório de dados herda a ACL do perfil do usuário (`%LOCALAPPDATA%`), inacessível a
  outros usuários comuns, mas acessível a administradores e a processos do próprio usuário.
  Ajustar ACLs exigiria `pywin32` ou `icacls` (subprocesso, que é proibido); decisão adiada.
- **TOCTOU em caminhos**: entre validar e abrir um diretório, ele pode ser trocado por um
  link. `list_files` revalida o caminho na thread de trabalho imediatamente antes do
  `scandir` e não segue links das entradas, mas uma janela pequena continua existindo. Quando
  houver leitura de conteúdo, abrir com `O_NOFOLLOW` (POSIX) e conferir o handle aberto.
- **Timeout de código síncrono**: threads Python não podem ser interrompidas. Um handler
  síncrono que estoura o timeout tem o resultado descartado, mas a thread termina sozinha.
  Mitigação: handlers com trabalho limitado (máximo de entradas/bytes) e semáforo por ferramenta.
- **Delimitadores não são uma barreira absoluta**: `wrap_untrusted` reduz a injeção de prompt,
  mas não a elimina. A proteção real é que nada perigoso acontece sem aprovação humana.
- **Rate limit em memória**: zera ao reiniciar; adequado para um processo local único. Em
  modo local, todos os clientes compartilham o IP `127.0.0.1`, então o limite é global.
- **Desligamento e abertura de programas não foram executados de verdade nos testes**
  (usam backend falso); a Lixeira e a descoberta de programas foram verificadas no Windows real.
- **Abrir um programa é amplo**: inclui terminais (PowerShell, Prompt de Comando). Abrir a
  janela não executa nada, mas, uma vez aberta, ela está nas mãos de quem usa o PC.
- **Credenciais de mensagem em texto no `rafael.env`**: protegidas só pela ACL do perfil.
  Use senha de app (e-mail) e tokens que você possa revogar.
- **Memória e conversas sem criptografia própria**: ficam no SQLite da pasta de dados,
  protegidas pela ACL do perfil do Windows. Quem tem acesso à sua conta lê esses dados.
- **O texto do modelo não é verificado**: um provider real poderia escrever "nota criada"
  mesmo com a ação pendente. A fonte de verdade são os `tool_calls` com status do executor,
  e o dashboard os mostra ao lado de cada resposta. O mock só monta texto a partir desses
  status.
- **HTTPS/WSS não foi exercitado nos testes**: o modo LAN exige TLS (validado na inicialização),
  mas o caminho com certificado real só será testado na Fase 7.
