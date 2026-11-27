# Correções v86 — Painel Ocioso e Chamada Rafael

## O que foi corrigido

Esta versão corrige a falha exibida quando você dizia **“Mostre o painel ocioso”**. O dispatcher apontava para um nome interno que não existia, embora o painel já estivesse implementado. Agora ele chama a função correta e transmite os argumentos da configuração pelo nome, evitando que o limite de inatividade fosse confundido com a lista de pastas.

A chamada principal do assistente também foi ajustada para **Rafael**. A sessão Live agora recebe uma regra explícita: uma saudação ou pedido que contenha “Rafael” deve ser tratado como dirigido ao assistente. O nome legado “Jarvis” não é exigido nem priorizado.

> O nome Rafael melhora a instrução enviada à sessão Live, mas não transforma o microfone em um detector local permanente de palavra-chave. A qualidade final ainda depende da transcrição e da sessão Live estarem ativas. O botão de enviar e o campo de texto continuam sendo alternativas confiáveis.

## Como testar

| Teste | O que deve acontecer |
|---|---|
| “Rafael, mostre o painel ocioso.” | O Rafael responde com CPU, memória, alertas e lembrete de saúde, sem mensagem de automação indisponível. |
| “Rafael, gere meu relatório de hoje.” | O Rafael prepara o resumo local das automações. |
| “Rafael, ative as automações de inatividade.” | O recurso pede confirmação antes de manter automações ativas. |
| “Olá, Rafael.” | A sessão Live deve reconhecer a fala como direcionada ao assistente. |

## Reparo opcional do suporte Windows

O instalador `instalar_sentinela_windows.bat` agora recupera uma instalação incompleta do suporte de eventos Windows. Ele remove a versão defeituosa, reinstala o componente sem cache e executa o registro local necessário. O aviso `Ignoring invalid distribution ~in32` não é uma falha do Rafael; indica metadados restantes de uma instalação anterior do pacote de integração com Windows.

Feche o Rafael antes de executar o instalador. Clique com o botão direito no arquivo e selecione **Executar como administrador** somente se o próprio instalador informar que não conseguiu concluir o registro local. O instalador não ativa a Sentinela, não cria regra de firewall e não modifica a inicialização do Windows; isso continua sendo decidido pelo painel do Rafael.

## Validação

Foram executados testes de painel, configuração nomeada, instrução de chamada Rafael, regressão completa, compilação e auditorias estáticas. A validação aprovou **444 testes**, **175 arquivos** na auditoria estática e o catálogo com **82 ferramentas declaradas e 83 rotas tratadas**.
