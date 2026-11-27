# Rafael Mobile

Aplicativo Android companion para conversar com o Rafael que roda no PC pela mesma rede local.

## Recursos

- Chat do Rafael no PC dentro do aplicativo.
- Envio de vários arquivos pelo seletor do Android.
- Botão de voz nativo: `AudioRecord` envia PCM 16 kHz para `/ws/phone-audio`.
- Resposta de voz do PC em PCM 24 kHz usando `AudioTrack`.
- Não precisa de uma segunda IA no celular: o processamento continua no PC.
- Pareamento por IP/porta + chave de 6 caracteres do painel remoto.
- Comunicação restrita à rede local configurada pelo Rafael.

## Como conectar

1. No Rafael PC, ative o painel remoto e gere a chave.
2. Descubra o IP do PC, normalmente algo como `192.168.1.20`.
3. No app, informe `http://192.168.1.20:8000` e a chave.
4. Depois de conectado, o chat e os arquivos usam a mesma interface web do Rafael.
5. Para voz, toque em `VOZ`; o microfone do Android vai para a sessão Live do PC e o áudio de resposta volta para o celular.

## Compilar

Abra `android/RafaelMobile` no Android Studio e execute o módulo `app`.

O projeto usa Java/Kotlin padrão + WebView + OkHttp. Não há modelo de IA no Android, mantendo o aplicativo pequeno e transferindo o processamento para o PC.
