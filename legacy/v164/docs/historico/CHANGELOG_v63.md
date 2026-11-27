# CHANGELOG v63 — Rafael

## Objetivo

A versão v63 concentra-se em reduzir o trabalho contínuo da interface, limitar o crescimento de memória e evitar sondagens repetidas de hardware. O caminho de áudio PCM e a captura do microfone foram deliberadamente mantidos fora da refatoração.

## Alterações principais

| Área | Alteração | Efeito esperado |
|---|---|---|
| HUD | O modo essencial utiliza intervalo visual mínimo de 300 ms | Menos repaints e menor uso de CPU em PCs fracos |
| HUD durante fala | O intervalo visual mínimo passou a 180 ms no modo essencial | Menos concorrência do Qt com a reprodução de voz |
| Métricas | Snapshots repetidos em menos de 0,75 s são reaproveitados | Menos chamadas redundantes ao `psutil` |
| GPU | Importação e inicialização do NVML ficam em cache | Evita reabrir a API do driver em cada amostragem |
| Sensores lentos | GPU e temperatura são consultados com menor frequência nos perfis Lite e Ultra Lite | Menos ativação de WMI/NVML e menor custo de polling |
| Política visual | QTimers só são reiniciados quando o intervalo realmente muda | Menos trabalho no loop de eventos |
| Recuperação visual | A HUD volta a funcionar quando o nível crítico termina | Corrige a possibilidade de permanecer pausada após a recuperação |
| Log visual | O `QTextEdit` mantém no máximo 500 blocos | Evita crescimento indefinido de RAM durante sessões longas |
| Fila cosmética | A animação do log mantém no máximo 64 mensagens pendentes | Evita acúmulo de texto não essencial quando a interface está ocupada |
| Histórico da sessão | O resumo mantém somente os 80 turnos mais recentes | Evita crescimento ilimitado de memória em sessões muito longas |

## Contratos preservados

Os seguintes valores e regras continuam protegidos:

| Contrato | Valor/regra |
|---|---:|
| `CHUNK_SIZE` de entrada | 512 |
| `PLAYBACK_BLOCK_SIZE` de saída | 2048 |
| `PLAYBACK_QUEUE_MAX` | 64 |
| Prefill PCM | 24.000 bytes, aproximadamente 500 ms |
| Margem do buffer PCM | 144.000 bytes, aproximadamente 3 s |
| Escrita do callback | Continua direta e simples; não foi movida para `asyncio` |
| Microfone | Captura, callback, fila e normalização PCM não foram alterados |
| Workers opcionais | Continuam desligados por padrão |

A otimização não altera o modelo Live, a latência do PortAudio, o tamanho dos blocos, o prefill, o buffer de reprodução, a fila do microfone ou o callback de áudio.

## Validação

A compilação foi aprovada e a suíte completa passou com **318 testes**. A auditoria estática confirmou `STATIC_AUDIT_OK files=127`. A auditoria do catálogo confirmou `CATALOG_AUDIT_OK declared=63 handled=64`. Uma checagem AST confirmou os cinco contratos numéricos de áudio e a ausência de `to_thread(stream.write`.

Não foi declarado um percentual fixo de redução de CPU ou RAM, porque esse resultado depende do hardware, do driver gráfico, da resolução da janela e dos programas abertos no computador do usuário. A versão reduz o trabalho conhecido e deve ser comparada no PC real por meio do indicador de CPU do processo Rafael.

## Limites mantidos

As melhorias são visuais e de gerenciamento de memória. Elas não desligam recursos essenciais, não removem ferramentas de criação de sites e aplicativos, não executam código gerado, não instalam dependências automaticamente e não alteram o funcionamento do microfone ou da voz.
