# Rafael v152 — Gravação Inteligente

Adiciona uma gravação local e controlada por comando explícito, sem modificar o pipeline existente de microfone/Gemini Live.

## Captura

- Tela do monitor principal.
- Microfone do Windows em stream separado.
- Áudio reproduzido pelo Windows via WASAPI loopback.
- Áudio e vídeo ficam em arquivos locais durante a gravação.
- FFmpeg é usado, quando disponível, para montar o MP4 final com os dois canais de áudio.

## Pós-análise

Após parar, o Rafael cria `analysis.json` e `relatorio_inteligente.md` com trechos candidatos a destaque. A pontuação combina:

- atividade de voz/microfone;
- atividade do áudio do computador;
- mudanças visuais de cena.

Os trechos são marcados com início/fim e o motivo do destaque.

A análise é **local por padrão** e não faz upload automático do vídeo para serviços externos. A versão atual não faz transcrição sem uma etapa explícita de reconhecimento de fala/IA.

## Comandos

- `Rafael, comece a gravar.`
- `Rafael, grave minha tela com áudio.`
- `Rafael, pare a gravação.`
- `Rafael, analise a gravação.`
- `Rafael, marque os momentos importantes.`

## Dependências

`mss`, `sounddevice`, `numpy` e OpenCV já fazem parte das camadas existentes do projeto. Para gerar o MP4 final, instale o executável `ffmpeg` no Windows e deixe-o disponível no PATH. Sem FFmpeg, o Rafael preserva o AVI da tela e os WAVs para não perder a gravação.

## Privacidade

Iniciar pela ferramenta requer `confirmed=true`; o atalho de voz é tratado como um comando explícito do usuário. O Rafael não inicia gravações automaticamente em segundo plano.
