# Rafael v91 — Centro Local de Operações

## Finalidade

O Centro Local de Operações reúne consultas pontuais de desempenho, rede, alertas, foco e OCR. Ele foi criado para PCs modestos: nenhuma consulta inicia um worker, coleta teclas, abre webcam, grava áudio, captura a tela ou transmite dados.

## Comandos

| Pedido ao Rafael | Efeito local |
|---|---|
| “Rafael, mostre o resumo local do PC.” | Mostra CPU, RAM, rede, Sentinela e foco em uma única consulta. |
| “Rafael, analise o desempenho do PC.” | Faz de uma a cinco amostras limitadas de CPU e RAM. |
| “Rafael, verifique a rede agora.” | Mostra interfaces, gateway, portas locais em escuta e total de conexões estabelecidas. |
| “Rafael, mostre os alertas locais.” | Exibe os alertas já registrados pela Sentinela. |
| “Rafael, leia o texto desta imagem: `C:\caminho\arquivo.png`.” | Executa OCR apenas no arquivo indicado. |
| “Rafael, ative o foco de mídia.” | Pede confirmação antes de ativar o foco reversível. |
| “Rafael, explique a privacidade do centro local.” | Mostra o contrato de captura e retenção. |

## Limites de segurança

> O Centro Local não é um keylogger, não mantém OCR, não faz vigilância de webcam e não envia resultados à internet. Os monitores contínuos continuam desligados até uma ativação explícita da Sentinela ou dos alertas de recursos.

O OCR somente aceita um arquivo existente escolhido pelo usuário. A criação de regras de firewall, alteração de perfil térmico, suspensão de processos, limpeza de arquivos, inicialização com o Windows e qualquer envio externo continuam em ferramentas próprias, com confirmação por ação.

## Relação com a Sentinela Local

O Centro Local consulta a Sentinela, mas não a inicia. Para ligar um monitor contínuo, use os comandos já existentes da Sentinela e confirme a alteração. Para encerrar tudo, peça para desativar a Sentinela Local.

## Etapa seguinte

A próxima etapa amplia o Rafael com assistência conectada para pesquisa, formulários, reuniões e e-mail. Ela mostrará prévias e solicitará confirmação antes de preencher, submeter, enviar, publicar ou executar qualquer operação externa.
