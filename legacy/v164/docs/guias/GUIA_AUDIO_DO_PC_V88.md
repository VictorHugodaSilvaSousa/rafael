# Áudio reproduzido no PC — Rafael v88

## Diagnóstico atual

O Rafael escuta somente o **microfone configurado como entrada**. Por isso, a resposta que apareceu no chat está correta: ele não recebe automaticamente o som que sai das caixas, fones, navegador, jogo ou vídeo do computador.

Isso não é uma falha da conversa nem do microfone. O Windows separa dispositivos de **entrada** e **saída**. Para o Rafael entender uma música, vídeo ou chamada reproduzida no PC, seria necessário fornecer uma segunda entrada de captura chamada normalmente de **Stereo Mix/Mixagem Estéreo**, ou usar um dispositivo virtual de loopback instalado e configurado pelo usuário.

> O Rafael v88 não inicia captura do áudio do PC em segundo plano, não grava esse áudio e não o envia automaticamente. Essa decisão preserva privacidade, evita duplicar a voz do próprio Rafael e mantém o perfil Lite leve.

## O que o Rafael consegue fazer hoje

| Situação | Resultado atual |
|---|---|
| Você fala no microfone | Rafael escuta e responde pela sessão de voz. |
| Rafael está falando e você começa a falar | Rafael interrompe a própria fala localmente. |
| Um vídeo, jogo ou música toca no PC | Rafael não escuta esse som automaticamente. |
| Você envia um arquivo de áudio ou vídeo | Rafael pode analisá-lo quando o recurso e a dependência correspondente estiverem disponíveis. |

## Próximo passo seguro, se você quiser adicionar esse poder

O modo correto é adicionar um comando explícito, por exemplo: **“Rafael, ouça o áudio do computador por 30 segundos”**. Antes de iniciar, a interface deve mostrar que o áudio do sistema será capturado apenas durante aquela ação; ao término, a entrada é encerrada e nenhum arquivo é salvo. O modo deve permanecer desligado por padrão.

Há duas rotas possíveis no Windows: usar **Mixagem Estéreo**, quando o driver oferece esse dispositivo de entrada, ou instalar/configurar um cabo de áudio virtual. A primeira não instala nada, mas não existe em todos os drivers. A segunda pode funcionar em mais máquinas, porém exige instalação e alteração manual dos dispositivos de áudio, portanto só deve ser feita com confirmação explícita.

## Correção incluída no v88

O cálculo de intensidade usado para a interrupção por fala deixou de depender de `audioop`, componente que gera aviso de obsolescência no Python 3.12 e deixa de existir no Python 3.13. Agora o Rafael calcula o RMS localmente a partir do bloco PCM atual. Não há retenção, gravação ou envio adicional de áudio, e os parâmetros do pipeline de voz foram mantidos.
