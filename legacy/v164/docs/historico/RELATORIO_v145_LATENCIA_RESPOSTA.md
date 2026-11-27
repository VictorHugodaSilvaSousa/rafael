# Rafael v145 — Otimização de Tempo de Resposta

## Problemas atacados
- Sessão Live carregava 104 declarações de ferramentas (~114 KB em JSON).
- Prompt completo tinha cerca de 25 KB de texto antes das mensagens.
- A voz usava recursos opcionais de transcrição de saída e retomada que não são necessários para respostas rápidas.
- O backend local textual permitia até 600 tokens por resposta simples.

## Solução
- Novo `fast_voice_mode`, ativado por padrão.
- Sessão Live rápida usa um catálogo compacto de ferramentas de alta frequência + `super_agent`/`agent_orchestrator`.
- Prompt de voz reduzido para instruções essenciais e respostas curtas.
- Transcrição de entrada permanece ativa; transcrição de saída é dispensada no modo rápido.
- Session resumption é dispensado no modo rápido.
- `RAFAEL_FAST_VOICE=0` desativa o perfil para diagnóstico/uso completo.
- Backend local simples limitado a 384 tokens por resposta e timeout reduzido para 75 s.

## Impacto esperado
O payload de declarações de ferramentas cai de aproximadamente 113.948 para 29.910 caracteres, uma redução de ~73,7%. O prompt de sistema do modo rápido também é muito menor.

A resposta não é artificialmente cortada: para tarefas complexas, o `super_agent` continua disponível para orquestrar as capacidades que não estão expostas individualmente no catálogo compacto.
