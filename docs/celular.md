# O Rafael no celular

O Rafael executa ações **no celular Android** pela ferramenta `phone_control`: abrir aplicativos, links, discador, alarmes e timers, controlar mídia e volume, ver bateria e tela. Ele fala com o celular pelo **ADB**, a ferramenta oficial do Android: nada é instalado no celular.

> **Estado:** a ferramenta foi testada com um celular simulado (as respostas do ADB), **não com um aparelho real**. A primeira vez no seu celular pode revelar diferenças entre marcas e versões do Android (nomes de pacote, comportamento de abrir apps). Se algo não abrir, o Rafael diz que não conseguiu em vez de fingir.

## Como ligar (uma vez)

1. No celular: *Configurações > Sobre o telefone*, toque 7 vezes em **Número da versão** para liberar as **Opções do desenvolvedor**.
2. Em *Opções do desenvolvedor*, ligue **Depuração USB** (ou **Depuração sem fio**, para parear pelo Wi-Fi).
3. Baixe o **platform-tools** do Android (developer.android.com/tools/releases/platform-tools) e extraia em `C:\platform-tools`. O Rafael também procura o `adb` no PATH e em `Downloads\platform-tools`.
4. Ligue o cabo USB e, no celular, toque em **Permitir** na pergunta "Permitir depuração USB?".
5. Teste: peça "mostre o status do meu celular".

## O que ele faz

| Peça | Exemplo |
|---|---|
| Abrir apps | "abre o WhatsApp no celular" (ele confirma se o app ficou na tela) |
| Abrir links | "abre o youtube.com no celular" |
| Discar | "ligue para 61 99999-1234": abre o discador já preenchido; **você** toca em ligar |
| SMS | "mande um SMS para 61 99999-1234: chego às 19h": abre o editor preenchido; **você** toca em enviar |
| Alarme e timer | "alarme às 7h30", "timer de 10 minutos" |
| Mídia e volume | "pausa a música no celular", "volume mais 3 passos" |
| Teclas | "home", "voltar", "recentes", "bloquear a tela" |
| Brilho e Wi-Fi | "brilho 50%", "desligue o Wi-Fi do celular" |
| Status | bateria, carregando, tela ligada, modelo e versão do Android |
| Print da tela | só com aprovação a cada vez; o arquivo fica no PC |

Apps com nome conhecido (WhatsApp, Instagram, YouTube, Chrome, Maps, Spotify, Telegram, Uber...) abrem direto. Os outros são procurados pelo nome entre os apps instalados; se houver mais de um parecido, o Rafael pergunta qual.

## Segurança

- **Aprovação:** tudo que muda o celular abre o diálogo de aprovação no PC. Ler o status e listar aparelhos é livre.
- **Liberação por tempo:** "libere o celular por 30 minutos" deixa abrir apps, links, mídia, volume, alarmes, brilho e Wi-Fi sem perguntar a cada vez. **Print da tela nunca entra**. "Revogue a liberação do celular" desfaz.
- **O que ele nunca faz:** digitar PIN ou desbloquear, tocar em botões da tela, ler mensagens ou notificações, ligar ou enviar SMS sozinho.
- **Validação:** pacote, número, URL e horários são conferidos antes de chegar à shell do celular, e o texto é citado com aspas seguras (nada vira comando). Links passam pelas mesmas regras de privacidade do PC (URL com dado pessoal ou da rede de casa é barrada).
- **Privacidade:** o print do celular fica só no PC e nunca vai para a nuvem; o texto de um SMS que carrega CPF, telefone ou e-mail aparece com aviso no diálogo.

## Limites

- Precisa do cabo (ou da depuração sem fio) e do `adb` no PC; sem isso o Rafael explica como ligar.
- Só Android. iPhone não tem equivalente aberto ao ADB.
- Celular com a tela bloqueada pode ignorar abrir apps; o Rafael avisa "não confirmei".
- Um aplicativo no próprio celular (assistente que roda no aparelho, sem PC) não existe ainda. O app em `legacy/v164/android` só controla o PC pela rede local.

## Código

[`core/phone.py`](../legacy/v164/core/phone.py), [`actions/phone_control.py`](../legacy/v164/actions/phone_control.py) e `tests/test_phone.py`.
