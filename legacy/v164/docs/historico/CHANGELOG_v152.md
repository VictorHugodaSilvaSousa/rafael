# Rafael v152

## Gravação inteligente

- Captura local coordenada de tela + microfone + áudio do Windows.
- Não altera o pipeline de microfone/Gemini Live existente.
- Bufferiza áudio fora dos callbacks para evitar I/O de disco em tempo real.
- Codificação final com FFmpeg opcional.
- Análise pós-gravação baseada em energia de áudio e mudanças visuais.
- Gera `analysis.json` e `relatorio_inteligente.md`.
- Comandos de voz locais para iniciar, parar e analisar.
- Confirmação obrigatória no dispatcher de ferramenta.
