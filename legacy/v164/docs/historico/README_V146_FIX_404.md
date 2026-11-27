# v146 — Correção de fallback local

- Corrige retries do Ollama após ConnectionError sem variáveis fora de escopo.
- Descobre automaticamente um modelo instalado quando o modelo configurado não existe.
- Evita repetir a mensagem antiga sobre URL `/api`; agora o 404 é interpretado como falta de modelo compatível quando `/api/tags` responde.
- Mantém comandos básicos determinísticos para não depender do LLM local.
- Não altera PCM nem captura de microfone.
