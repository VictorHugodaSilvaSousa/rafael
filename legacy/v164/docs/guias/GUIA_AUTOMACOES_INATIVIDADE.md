# Guia das Automações de Inatividade — Rafael v85

## Finalidade e ativação

As automações de inatividade funcionam como uma extensão local da **Sentinela Local**. Elas permitem que o Rafael prepare relatórios, identifique duplicados e gere prévias de manutenção enquanto o computador está ocioso. Permanecem **desligadas por padrão** e só trabalham quando a Sentinela e as automações são ativadas de forma explícita.

> A automação pode analisar e avisar durante a inatividade. Ela não exclui arquivos, encerra programas, limpa dados, lê e-mails reais nem envia mensagens automaticamente.

No painel **◉ LOCAL SENTINEL**, use **AUTOMAÇÕES OCIOSAS: ATIVAR**. O mesmo resultado pode ser solicitado por voz: “Rafael, ative as automações de inatividade.” Para interromper tudo, diga: “Rafael, pare as automações de inatividade.”

## Recursos disponíveis

| Recurso solicitado | Comando natural | Resultado atual | Confirmação necessária |
|---|---|---|---|
| Auditor de duplicados | “Rafael, procure arquivos duplicados em [pasta].” | Compara arquivos por hash e gera grupos verificados. | Não para analisar; mover ou excluir continua fora da automação. |
| Relatório do dia | “Rafael, gere meu relatório de hoje.” | Salva um resumo local de atividade, alertas e tarefas. | Não. |
| Painel de proteção de tela | “Rafael, mostre o painel ocioso.” | Prepara dados minimalistas de CPU, RAM, alertas e lembrete de saúde. | Não. |
| Prévia de cache | “Rafael, veja os caches do navegador.” | Estima caminhos elegíveis de cache temporário. | Não. |
| Limpeza de cache | “Rafael, limpe os caches aprovados.” | Remove somente os alvos exibidos na prévia. | **Sim**, no momento da limpeza. |
| Recursos pesados | “Rafael, veja processos pesados.” | Lista candidatos de segundo plano por consumo. | Não para listar. |
| Suspender ou encerrar processo | “Rafael, feche [processo].” | Executa somente a ação solicitada após revisão. | **Sim**, sempre. |
| Alerta silencioso de segurança | “Rafael, verifique a segurança enquanto estou fora.” | Correlaciona inatividade, CPU anômala e alertas já observados pela Sentinela. | Não para alertar. |
| Assuntos de e-mail | “Rafael, classifique estes assuntos.” | Classifica somente textos de assuntos fornecidos por você ou por integração futura de leitura. | Não para textos fornecidos. |

## Limites de privacidade e proteção

O auditor só aceita pastas locais explícitas, como projetos, documentos ou downloads. Ele ignora por padrão áreas sensíveis do sistema e não altera arquivos. As prévias de cache não incluem senhas, cookies de sessão, histórico de chat, anexos ou credenciais. A limpeza exige confirmação e opera apenas em alvos apresentados anteriormente.

O classificador de e-mail não está conectado a uma caixa de entrada nesta versão. Isso é intencional: uma futura integração deverá ser configurada separadamente, em modo somente leitura, e continuará sem enviar ou rascunhar mensagens sem autorização. O Rafael pode, entretanto, classificar uma lista de assuntos que você copie e cole na conversa.

## Consumo e comportamento em segundo plano

O supervisor da Sentinela verifica o estado de inatividade em intervalos baixos e delega tarefas mais pesadas apenas após um período ocioso. A busca de duplicados só começa mediante comando e em uma pasta indicada. Relatórios e painéis usam dados já disponíveis da Sentinela; não ligam câmera, não iniciam captura de microfone e não modificam o pipeline PCM de voz.

## Como validar no seu PC

Depois de extrair o pacote, abra o Rafael normalmente e ative a Sentinela. Ative as automações pelo painel e teste primeiro com uma pasta pequena de documentos. Verifique a lista de duplicados e a prévia de cache. Ao confirmar qualquer ação mutável, leia a mensagem de confirmação antes de prosseguir. Se desejar interromper imediatamente, use o botão **PARAR** da Sentinela ou feche o Rafael.
