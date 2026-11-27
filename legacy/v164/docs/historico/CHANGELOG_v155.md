# Rafael v155 — Autoadaptação, Governança de Recursos, DAG e Integridade

- Corrigido o bug crítico `JarvisLive._pop_mic_chunk` ausente, que derrubava o worker de envio de áudio e provocava reconexões repetidas do Gemini Live.
- Adicionado reward loop local com recompensa implícita após 30s sem correção e feedback negativo por interrupção.
- Adicionada penalidade de latência para rotas/ferramentas acima de 1,5s, com sinalização de fallback.
- Adicionado governor térmico/CPU/RAM integrado ao modo de baixo consumo e pausa reversível do cron secundário.
- O Super Agent agora valida e expõe níveis topológicos de DAG e rejeita dependências desconhecidas/ciclos.
- Monitor IFB ganhou validação explícita de certificado TLS e fingerprint de scripts, com alerta de segurança para mudanças abruptas.
- Mantido o pipeline PCM/microfone sem reconfiguração.
