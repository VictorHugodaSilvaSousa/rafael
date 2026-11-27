# Rafael v157 — Estabilidade da Fala Live

- Trata GoAway como renovação planejada, sem interromper o áudio em reprodução.
- O socket em draining deixa de receber novos turnos, mas mantém a resposta atual até o servidor encerrar.
- Ao fim do receive stream, o runtime dá uma janela curta para escoar PCM já enfileirado antes de parar o worker de áudio.
- Mantido o pipeline PCM/microfone; nenhuma configuração do callback de entrada foi alterada.
- Evita que a penalização de latência de uma ferramenta seja confundida com uma ordem para cortar a fala.
