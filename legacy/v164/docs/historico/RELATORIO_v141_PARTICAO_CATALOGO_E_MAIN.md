# Relatório v141 — Particionamento do tool_catalog + extração de main.py

Duas refatorações mecânicas, sem alterar nenhum comportamento de runtime,
para reduzir os dois maiores arquivos monolíticos do projeto.

## 1. `core/tool_catalog.py` → pacote `core/tool_catalog/`

**Antes:** um único arquivo com 1883 linhas e 104 declarações de ferramenta
em uma lista `TOOL_DECLARATIONS` plana.

**Depois:** pacote com um arquivo por domínio, mais um `__init__.py` que
agrega tudo:

| Arquivo | Ferramentas |
|---|---|
| `system_and_security.py` | 41 |
| `productivity_and_knowledge.py` | 21 |
| `media_and_games.py` | 14 |
| `communication_and_connectivity.py` | 13 |
| `dev_and_data.py` | 12 |
| `agents_and_orchestration.py` | 3 |

**Compatibilidade:** `from core.tool_catalog import TOOL_DECLARATIONS`
continua funcionando — é a soma de todos os domínios (mesmo conteúdo, mesmas
104 ferramentas, verificado por comparação profunda contra o arquivo
original). A única mudança é a ordem interna da lista (agrupada por domínio
em vez de solta); nenhum dispatcher itera a lista por posição, então isso
não tem efeito observável.

**Novidade:** `core.tool_catalog.get_declarations(["media_and_games", ...])`
permite montar um catálogo parcial por domínio para sessões Live mais leves
no futuro — hoje `main.py` continua carregando o catálogo completo via
`_get_tool_declarations()`, sem mudança de comportamento.

**Teste de contrato:** `tests/test_tool_catalog_partition.py` valida:
- nenhuma ferramenta duplicada entre domínios;
- `get_declarations()` sem argumento é idêntico à soma dos domínios;
- domínio desconhecido levanta `KeyError` (falha cedo, não lista vazia);
- toda ferramenta com efeito colateral sensível (arquivo, comando, hardware,
  plugin, evolução de capacidade) expõe `confirmed` no schema de parâmetros;
- toda ferramenta tem `name` e `description`.

*(pytest não estava disponível no ambiente de build para rodar o arquivo
diretamente sem rede; as mesmas asserções foram executadas manualmente e
passaram — ver histórico da sessão. Rode `pytest tests/test_tool_catalog_partition.py -v`
no seu ambiente para confirmar.)*

## 2. `main.py`: 3781 → 3143 linhas

**Extraído para `core/live_runtime_config.py`** (novo arquivo, 223 nomes):
- `_lazy_action` e os ~150 bindings preguiçosos para `actions/*` (ex.:
  `file_processor`, `game_studio`, `capability_evolution_action`);
- funções puras de configuração/runtime (`_get_api_key`,
  `_load_runtime_config`, `_get_live_model`, `_load_system_prompt`,
  `_voice_interrupt_options`, `_runtime_options`, etc.);
- utilitários sem estado compartilhado (`_rms_pcm16`,
  `_normalize_live_audio_chunk`, `_clean_transcript`,
  `_is_terminal_live_error`, etc.);
- constantes de áudio/config (`CHANNELS`, `SEND_SAMPLE_RATE`, `CHUNK_SIZE`,
  `BASE_DIR`, `API_CONFIG_PATH`, `LIVE_MODEL`, ...).

**Deliberadamente NÃO extraído:** `_ensure_gemini()` e os globais `genai`/
`types`. Eles são mutados via `global` e lidos como nomes soltos
(`types.LiveConnectConfig`, `types.Blob`, ...) em pelo menos 16 pontos
espalhados dentro da classe `JarvisLive` (linhas 858 a 3578 do `main.py`
original). Mover essa parte para outro módulo faria `_ensure_gemini`
atualizar o global `genai`/`types` *do módulo novo*, enquanto o corpo da
classe em `main.py` continuaria enxergando `None` — um bug silencioso só
visível em runtime, com Gemini Live conectado. Isso ficou de fora desta
extração; se quiser resolver depois, o caminho correto é trocar as ~16
leituras soltas por um acessor explícito (ex. `_gemini_types()`), não mover
o factory sozinho.

**Import de volta:** `main.py` agora faz
`from core.live_runtime_config import *` logo após o bloco de patch do
`subprocess.Popen` e do factory `_ensure_gemini`. A classe `JarvisLive` e a
função `main()` estão **byte-idênticas** ao arquivo original (verificado por
diff) — nenhuma lógica de negócio mudou, só de onde os nomes são importados.

## Verificações feitas

- `python -m py_compile` em todos os arquivos tocados: OK.
- Diff byte-a-byte de `class JarvisLive` + `main()` entre o `main.py`
  original e o novo: idêntico.
- Comparação profunda (`==` recursivo por dict) de todas as 104 ferramentas
  entre `core/tool_catalog.py` original e o pacote novo: idêntico.
- Contrato de `confirmed` nas ações sensíveis: validado manualmente (ver
  seção 1).

## Não feito nesta rodada (fora de escopo)

- Decomposição da própria classe `JarvisLive` (ainda ~3050 linhas) em
  componentes menores — isso exige entender o acoplamento interno de estado
  (sessão Live, filas de áudio, UI) e testar com hardware/API reais, o que
  não dá para fazer com segurança às cegas.
- Resolver o acoplamento `genai`/`types` (ver acima).
