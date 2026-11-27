# Plugins e Preferências Live do Rafael

Este guia descreve as extensões locais e as preferências opcionais da conversa por voz. A implementação preserva o princípio **local-first**: nada é ativado em segundo plano, nenhum código de plugin é executado durante a descoberta e o pipeline de áudio e microfone do Rafael não é modificado.

## Gerenciador de plugins

Um plugin é um arquivo `.py` colocado na pasta `plugins/`. O Rafael apenas lê o dicionário literal chamado `PLUGIN` por análise estática; portanto, listar plugins não importa nem executa o código do arquivo. O painel **◈ PLUGIN MANAGER** também realiza somente essa leitura declarativa.

| Estado no painel | Significado | Ação recomendada |
|---|---|---|
| **DESLIGADO** | O manifesto é válido, mas o plugin não está autorizado. | Revise o arquivo e ative somente se confiar nele. |
| **ATIVO** | A autorização local persistente foi registrada. | Mantenha-o ativo apenas enquanto necessário. |
| **QUEBRADO** | O manifesto é inválido, incompleto ou conflita com uma ferramenta do núcleo. | Corrija ou remova o arquivo; o núcleo e os demais plugins continuam disponíveis. |

> **Limite de segurança desta versão:** ativar um plugin registra sua autorização, mas não executa automaticamente o código `run()` e não envia seu código para o Gemini Live. Essa separação impede que um arquivo colocado em `plugins/` ganhe execução arbitrária no computador apenas por ser descoberto. Uma futura execução exigirá um desenho isolado, permissões explícitas por capacidade e nova confirmação.

### Como criar e autorizar um plugin

Copie `plugins/_template.py`, renomeie a cópia, e edite somente os dados do dicionário `PLUGIN`. Os identificadores e nomes das ferramentas devem usar letras minúsculas, números e sublinhado; cada plugin declara entre uma e oito ferramentas. Os nomes não podem repetir ferramentas centrais ou ferramentas de outros plugins.

Depois de salvar o arquivo, abra o painel **◈ PLUGIN MANAGER** e escolha **ATIVAR**. A interface pede confirmação explícita. A preferência é gravada localmente em `memory/plugin_state.json` e pode ser desfeita por **DESATIVAR**.

| Forma de uso | Pedido ou ação |
|---|---|
| Consultar pelo chat/voz | `Rafael, liste meus plugins.` |
| Consultar erros | `Rafael, qual plugin está quebrado?` |
| Autorizar | `Rafael, ative o plugin nome_do_plugin.` e confirme na etapa solicitada. |
| Revogar autorização | `Rafael, desative o plugin nome_do_plugin.` e confirme. |
| Abrir painel visual | Clique em **◈ PLUGIN MANAGER** no menu rápido. |

Não baixe ou habilite plugins de origem desconhecida. Um arquivo Python pode conter instruções que não são visíveis no manifesto; por isso, a autorização deve ser uma decisão consciente do usuário.

## Preferências opcionais da conversa Live

O Rafael pode receber duas preferências de conversa por meio de uma instrução de sistema compatível. Elas ficam **desligadas por padrão** e não alteram o áudio PCM, o microfone, as filas, os blocos ou as configurações de reprodução.

| Preferência | Efeito esperado | Limite importante |
|---|---|---|
| `adaptive_tone` | Pede respostas mais calmas, acolhedoras ou objetivas conforme o contexto da fala. | É uma orientação ao modelo, não uma leitura garantida de emoção. |
| `directed_speech_only` | Pede silêncio quando a fala parecer dirigida a outra pessoa, à TV ou a uma ligação. | É uma orientação ao modelo, não uma palavra de ativação nem uma garantia contra interpretações erradas. |

Para habilitar as duas opções, acrescente este bloco **dentro do mesmo objeto JSON** de `config/api_keys.json`, preservando as vírgulas corretas entre as chaves já existentes:

```json
"live_conversation_assist": {
  "adaptive_tone": true,
  "directed_speech_only": true
}
```

> Não adicione um segundo objeto JSON ao final do arquivo. O arquivo precisa ter apenas um objeto externo, com todas as configurações dentro dele.

Os campos experimentais de diálogo afetivo e áudio proativo disponíveis em algumas versões do SDK não são enviados pela configuração padrão. Em modelos preview, campos opcionais incompatíveis podem ocasionar a rejeição da sessão Live com os códigos 1007 ou 1008. O Rafael usa instruções textuais compatíveis para reduzir esse risco.

## Continuidade de sessão

A retomada de sessão já é opcional através de `live_session_resumption`. A compressão de contexto por janela deslizante está documentada como possibilidade futura, mas permanece desligada: ela pode exigir versão de API e modelo compatíveis. O Rafael não promete sessão ilimitada quando o serviço Live, a conta ou a região impõem um limite de duração.

## Verificação local

No Windows, abra o terminal na pasta do Rafael e use o interpretador do ambiente virtual:

```bat
cd Mark-L-main
.venv\Scripts\python.exe -m pytest -q tests\test_plugin_manager.py tests\test_live_conversation_assist.py
```

Essa verificação não ativa plugins, não acessa a câmera, não envia dados de rede e não altera o áudio ou o microfone.
