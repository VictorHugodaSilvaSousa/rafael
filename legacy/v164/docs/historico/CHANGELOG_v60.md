# CHANGELOG v60 — Evolução Segura do Rafael

## Objetivo

A v60 adiciona adaptação local supervisionada sem permitir que o Rafael altere livremente o próprio código ou execute código gerado.

## Novidades

- Novo `core/evolution_manager.py`, carregado sob demanda pelo dispatcher.
- Memória local limitada para preferências, desempenho e eventos curtos.
- Filtro de dados sensíveis para impedir que tokens, chaves e senhas sejam registrados.
- Propostas declarativas de skills reutilizando o registro seguro existente.
- Teste em sandbox simulado, sem execução de Python, shell, downloads, processos ou drivers.
- Aprovação explícita antes de ativar uma proposta.
- Reversão explícita de propostas aprovadas.
- Comandos de status, observações, propostas, testes, aprovação, reversão e reset.
- Catálogo atualizado com `evolution_manager`.

## Proteções preservadas

- O Rafael não executa código gerado por ele mesmo.
- O núcleo não altera `main.py`, configuração pessoal, permissões ou sistema operacional automaticamente.
- O callback PCM, a fila, o buffer, o prefill, a latência, o microfone e a reprodução de áudio não são modificados pela evolução.
- A evolução não cria worker permanente nem serviço residente.
- O histórico local possui limites de quantidade e tamanho.

## Validação

- Suíte completa: 306 testes aprovados.
- Testes direcionados de evolução, skills, configuração e áudio: 37 aprovados.
- Auditoria estática e auditoria do catálogo aprovadas.
