# Rafael v147 — Otimização e Confiabilidade

## Melhorias implementadas

- Reuso de `requests.Session` no cliente LLM para evitar custo de conexão TCP/TLS a cada chamada.
- Cache curto da lista de modelos do Ollama para impedir consultas repetidas em sequência.
- Cooldown para relançamento do Ollama após falha, evitando tempestade de processos.
- Novo diagnóstico `llm_health` com provedor, URL, modelo ativo e latência, sem expor chaves.
- Novo `response_latency_guard` para classificar latência e sugerir redução de contexto/carga.
- Novo orçamento adaptativo `adaptive_runtime_budget` que reduz workers e tarefas pesadas sob CPU/RAM altas.
- Mantida compatibilidade com voz e sem alterações no formato PCM.
- Removidos artefatos `__pycache__`/`.pyc` do pacote para reduzir o tamanho da distribuição.

## Princípio de estabilidade

Falhas do backend local são tratadas como falhas de serviço, não como falhas fatais da aplicação. A interface, o microfone e os comandos determinísticos continuam independentes do LLM local.
