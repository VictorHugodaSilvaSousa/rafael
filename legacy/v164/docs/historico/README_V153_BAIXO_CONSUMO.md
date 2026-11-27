# Rafael v153 — Perfil de baixo consumo

Esta versão reduz o custo da gravação inteligente sem alterar o pipeline principal de microfone/Gemini Live.

- Gravação padrão: 5 FPS, 960x540.
- Limite de gravação ajustado para no máximo 10 FPS e 1280x720 por padrão.
- Análise visual durante a captura usa miniatura 64x36 e é executada a cada 5 quadros.
- Métricas de áudio do gravador são agregadas aproximadamente por segundo, reduzindo pressão no GIL/memória.
- Buffer de áudio do gravador usa blocos de 2048 frames.
- O áudio/microfone principal do Rafael permanece separado e não é reconfigurado por esta otimização.

Observação: se o CPU continuar em 100% mesmo com a gravação parada, o gargalo provavelmente está no ciclo do Gemini Live/alguma ferramenta ou processo externo. Nesse caso, use os logs do Rafael para identificar o processo responsável.
