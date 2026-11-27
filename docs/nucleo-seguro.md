# Núcleo seguro (`src/rafael`)

Assistente pessoal **local-first**. O LLM é tratado como um componente **não confiável** que
*sugere* ações; quem decide é o código do Rafael (schema, política de permissões, aprovação
humana, timeout e auditoria).

> **Estado atual: Fase 5b concluída.** Funcionam a API local, o dashboard, o chat com
> **conversa livre** via Ollama, a **memória pessoal opcional**, o histórico de conversas e
> as **ações sensíveis** (abrir programas, Lixeira, desligar/reiniciar, mensagens por
> e-mail/Telegram/Discord), todas com aprovação no painel. Ainda não há voz (Fase 6).
> Veja [docs/roadmap.md](docs/roadmap.md) e [docs/tools.md](docs/tools.md).

## Requisitos

- Python 3.11+ (testado em 3.12, Windows 10)
- Nenhuma chave de API. O provider padrão será `mock`.

## Instalar (usuário final)

Gere o pacote (ou use um já gerado):

```bash
python scripts/tasks.py dist      # → dist/rafael-0.1.0.zip
```

Extraia o zip e, no Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

O instalador:

- confere o SHA256 de cada arquivo;
- usa um Python 3.11+ já instalado e cria um ambiente isolado em `%LOCALAPPDATA%\Programs\Rafael`;
- instala as dependências **só com hashes conferidos**;
- cria o atalho *Menu Iniciar > Rafael* e mostra o segredo de login uma vez.

Desinstalar: *Menu Iniciar > Rafael > Desinstalar Rafael*. Seus dados são mantidos, a menos que você use `-RemoveData`. Detalhes em [installer/LEIA-ME.txt](installer/LEIA-ME.txt); no Linux, use `install.sh`.

## Instalação para desenvolvimento

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux:    source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env        # opcional; sem .env valem os padrões seguros
```

Para reproduzir exatamente as versões verificadas (com hashes):

```bash
python -m pip install --require-hashes -r requirements/dev.lock
python -m pip install --no-deps -e .
```

## Modo desenvolvimento (comando único)

```bash
rafael dev
```

Na primeira vez, o comando cria o banco e mostra o **segredo de login uma única vez**;
guarde-o. Depois, abra <http://127.0.0.1:8765>, cole o segredo e use o painel.
No chat (provider mock):

| Você digita | O que acontece |
|---|---|
| `status` | `get_system_status` roda direto (somente leitura) |
| `nota: Mercado \| pão e café` | `create_note` fica **pendente**; aprove na aba *Aprovações* |
| `notas` | lista suas notas |
| `lembrete em 10 minutos: beber água` | `create_reminder` pendente; quando vencer, aparece um aviso no painel |
| `lembretes` | lista lembretes pendentes |
| `arquivos documentos` | lista uma pasta liberada em `RAFAEL_FILE_ROOTS` |
| `programas spot` / `abrir Spotify` | lista / abre um programa do Menu Iniciar (aprovação) |
| `lixeira documentos/velho.txt` | move para a Lixeira (aprovação reforçada: digite `CONFIRMAR`) |
| `desligar` / `reiniciar` / `cancelar desligamento` | energia, com contagem de 60 s (aprovação reforçada) |
| `telegram eu: chego às 19h` | envia a um contato cadastrado (aprovação; veja `.env.example`) |

### Conversa livre com Ollama (modelo local)

1. Instale o [Ollama](https://ollama.com/download) e baixe um modelo: `ollama pull qwen2.5:3b`
2. No `.env` (desenvolvimento) ou em `%LOCALAPPDATA%\Rafael\rafael.env` (instalado):
   `RAFAEL_LLM_PROVIDER=ollama`
3. Reinicie o Rafael. Agora frases como *"anota que amanhã às 9h tenho dentista"* viram um
   lembrete pendente de aprovação.

Em PC sem GPU compatível, o modelo roda na CPU e pode levar dezenas de segundos por resposta.
Com GPU NVIDIA ou mais memória, `RAFAEL_LLM_MODEL=qwen2.5:7b` responde melhor.

### Conversa por voz (local)

No chat, **segure o botão 🎤** e fale; solte para enviar. Na primeira vez o navegador pede
permissão do microfone. A fala é transcrita **neste PC** (`faster-whisper`) e a resposta é
falada com a voz do Windows (Maria). Tudo passa pelas mesmas aprovações do texto.

- Desenvolvimento: `pip install -e ".[voice]"` (o instalador já inclui a voz).
- Voz clonada (opcional, com o [VoiceStudio](https://github.com/debpalash/VoiceStudio) aberto):
  `rafael voz importar C:\caminho\audio.wav --nome rafael`, depois `rafael voz usar rafael`
  (ou escolha na aba **Voz**). `rafael voz listar` mostra os perfis.

Outros comandos:

```bash
rafael init          # só inicializa (cria banco e segredo de login)
rafael check         # mostra configuração efetiva, versão do schema, endereço
rafael rotate-login  # novo segredo de login; revoga todas as sessões
```

O servidor escuta só em `127.0.0.1`. Para LAN é preciso `RAFAEL_ALLOW_LAN=true` **e** TLS.

Os dados ficam em `%LOCALAPPDATA%\Rafael` (Windows) ou `~/.local/share/rafael` (Linux),
nunca dentro do repositório. Para mudar: `RAFAEL_DATA_DIR`.

## Verificações (CI local)

Um único comando, igual em Windows e Linux:

```bash
python scripts/tasks.py check
```

Ele roda, em ordem: `pytest -q`, `ruff check .`, `mypy src`, `bandit -r src -c pyproject.toml`,
o scanner de segredos do repositório e `pip-audit`. Cada um pode ser rodado sozinho
(`python scripts/tasks.py test|lint|types|bandit|secrets|audit`). `make check` também
funciona onde houver `make`.

## Documentação

- [docs/security.md](docs/security.md): modelo de ameaça, fronteiras de confiança, controles
- [docs/architecture.md](docs/architecture.md): componentes e fluxo
- [docs/tools.md](docs/tools.md): pipeline do executor e catálogo de ferramentas
- [docs/decisions.md](docs/decisions.md): decisões técnicas registradas
- [docs/roadmap.md](docs/roadmap.md): fases e limitações conhecidas

## Licença

Proprietária, todos os direitos reservados. Veja [LICENSE](LICENSE).
