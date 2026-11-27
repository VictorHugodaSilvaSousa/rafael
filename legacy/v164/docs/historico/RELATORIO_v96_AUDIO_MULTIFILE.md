# Rafael v96 — Áudio estável + múltiplos arquivos

## Voz
- Aumentada a tolerância do playback PCM a jitter de rede, picos de CPU e drivers.
- Buffer de entrada de áudio ampliado sem descarte de chunks.
- Playback prefill aumentado para aproximadamente 700 ms.
- Buffer PCM ampliado para aproximadamente 5 s.
- Bloco de saída aumentado para 4096 frames para reduzir a frequência de callbacks do PortAudio.
- Microfone/captura PCM de entrada não foram alterados.

## Múltiplos arquivos
- `file_processor` agora aceita `file_paths` com até 32 arquivos.
- Arquivos duplicados são eliminados antes do processamento.
- Processamento normal é feito em sequência para manter baixo consumo de RAM.
- `multi_analyze`, `compare`, `cross_analyze` e `context` montam um contexto compartilhado limitado a 60 mil caracteres.
- A interface permite selecionar vários arquivos pelo diálogo e arrastar vários arquivos de uma vez.
- A ferramenta mantém compatibilidade com `file_path` para solicitações de arquivo único.

## Segurança e leveza
- Nenhum arquivo extraído é executado automaticamente.
- O limite de 32 arquivos evita explosão de tarefas/memória.
- O contexto compartilhado é limitado para impedir que dezenas de arquivos sejam enviados integralmente ao modelo.
- Não foram adicionados workers permanentes para arquivos.

## Validação
- Sintaxe Python validada em todo o projeto.
- 13 testes direcionados de processamento múltiplo/skills/arquivos passaram.
- A suíte que importa a interface gráfica continua dependente de `PyQt6` no ambiente de execução dos testes.
