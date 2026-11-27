# Ponte Rafael Mobile v93

## O que a ponte faz

A ponte permite que o Rafael Mobile consulte o estado do Rafael no PC e encaminhe apenas comandos declarados na lista de permissão. Ela é um servidor HTTP local de uso manual, desligado por padrão, preso a um endereço IPv4 privado escolhido pelo usuário e protegido por token.

> A ponte não é um túnel remoto. Não use IP público, redirecionamento de porta, VPN pública ou Wi-Fi aberto.

## Ativação

Peça ao Rafael para gerar o pareamento. Depois, forneça o IP privado do PC e confirme o início. O token é aleatório e pode ser revogado; ao revogar, o aplicativo perde a capacidade de consultar ou enviar comandos à ponte.

| Comando natural | Efeito |
|---|---|
| `Rafael, gere o pareamento do celular.` | Cria um token local novo. |
| `Rafael, inicie a ponte móvel no IP 192.168.0.25. Eu confirmo.` | Inicia a ponte privada na porta 8791. |
| `Rafael, mostre o estado da ponte móvel.` | Informa se a ponte está ativa. |
| `Rafael, pare a ponte móvel. Eu confirmo.` | Interrompe o servidor local. |
| `Rafael, revogue o pareamento móvel. Eu confirmo.` | Invalida o token atual. |

## Limites de segurança

A ponte não permite desligar/reiniciar o PC, instalar software, enviar e-mails, submeter formulários, acessar arquivos, webcam, áudio, tela ou controles de processo. Comandos de risco continuam sujeitos às mesmas confirmações do Rafael no PC.
