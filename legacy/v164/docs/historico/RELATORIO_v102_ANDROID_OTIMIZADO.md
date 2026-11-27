# Rafael v102 — otimização + Android Companion

## Melhorias principais

- O painel Android reutiliza o backend do Rafael PC em vez de executar uma IA no celular.
- O WebView mantém chat, histórico e upload de múltiplos arquivos.
- O Android possui captura de voz nativa com `AudioRecord` em PCM 16 kHz.
- O áudio de resposta do PC é enviado pelo mesmo WebSocket e reproduzido com `AudioTrack` em PCM 24 kHz.
- Um celular lento não bloqueia o áudio do PC: o envio para o telefone é fire-and-forget.
- Frames antigos do microfone são descartados quando a fila enche, preservando baixa latência.
- O microfone do PC é pausado enquanto o telefone estiver transmitindo, usando o controle `_phone_active` já existente.
- O botão de microfone da página web é ocultado no Android para evitar dois caminhos de captura concorrentes.
- O processamento de IA continua no PC, mantendo o APK pequeno.

## Testes

- `11 passed` nos testes direcionados de mobile, arquivos e ponte Android-PC.
- `python -m compileall -q .` passou.
- A suíte de áudio completa não pôde ser executada neste ambiente porque `PyQt6` não está instalado; isso é uma limitação do ambiente de teste, não um erro de sintaxe dos módulos alterados.

## Android

Projeto em `android/RafaelMobile`.
Abra a pasta no Android Studio e execute o módulo `app`.

O APK não é incluído porque este ambiente não possui o Gradle/Android SDK necessários para uma compilação Android confiável.
