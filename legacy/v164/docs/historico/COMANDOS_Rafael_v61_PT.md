# Comandos do Rafael v61 — Português

## 1. Iniciar e controlar o Rafael Lite

Execute os comandos no Prompt de Comando dentro da pasta `Mark-L-main` ou use o arquivo `Rafael_Manager.bat`.

| Comando | Função |
|---|---|
| `Rafael_Manager.bat start` | Inicia o núcleo do Rafael com a configuração atual. |
| `Rafael_Manager.bat stop` | Encerra o núcleo ativo. |
| `Rafael_Manager.bat restart` | Encerra e inicia novamente o núcleo. |
| `Rafael_Manager.bat status` | Mostra se o Rafael está ativo e quais workers estão desativados. |
| `Rafael_Manager.bat modules` | Lista os workers opcionais controláveis. |
| `Rafael_Manager.bat reset` | Remove os overrides de workers para a próxima sessão. |

## 2. Atalho da Área de Trabalho do Windows

O atalho é opcional e inicia o Gerenciador Rafael Lite, que por sua vez inicia o núcleo com `Rafael_Manager.bat start`.

```bat
Rafael_Manager.bat desktop status
Rafael_Manager.bat desktop add --confirm
Rafael_Manager.bat desktop remove --confirm
```

`status` apenas consulta. `add --confirm` cria `Rafael - Iniciar.lnk`. `remove --confirm` remove somente esse atalho. Sem `--confirm`, nenhuma criação ou remoção é realizada. A criação é compatível somente com Windows.

## 3. Workers opcionais e desempenho

Os workers opcionais ficam desligados por padrão para reduzir CPU e RAM. Para desativar ou reativar um worker na próxima inicialização:

```bat
Rafael_Manager.bat disable dashboard
Rafael_Manager.bat disable resource_monitor
Rafael_Manager.bat disable light_automations
Rafael_Manager.bat disable topic_monitor
Rafael_Manager.bat disable proactive

Rafael_Manager.bat enable dashboard
Rafael_Manager.bat enable resource_monitor
Rafael_Manager.bat enable light_automations
Rafael_Manager.bat enable topic_monitor
Rafael_Manager.bat enable proactive
```

As alterações são aplicadas à próxima sessão. O Gerenciador não modifica a configuração da chave da API nem o contrato de áudio.

## 4. Planilhas de alunos

Use `create` somente quando quiser criar uma planilha nova. Se um XLSX foi carregado, arrastado ou selecionado na interface, use `info` para consultar, `list` para listar e `find` para buscar. Nunca anuncie um arquivo carregado como criado.

As operações disponíveis são `create`, `info`, `status`, `list`, `find`, `add`, `update` e `remove`. O arquivo padrão é `memory/spreadsheets/alunos.xlsx`.

Exemplos conceituais para o Rafael:

```text
Criar uma nova planilha de alunos.
Carregar e consultar a planilha existente que enviei.
Listar os primeiros alunos da planilha.
Buscar a matrícula 12345.
Adicionar o aluno com nome Ana e matrícula 12345.
Alterar a turma do aluno da matrícula 12345.
Remover o aluno da matrícula 12345, mas só depois de me pedir confirmação.
```

A criação de uma nova planilha retorna “Nova planilha de alunos criada e salva neste caminho”. O carregamento de um arquivo existente retorna “Planilha existente carregada para consulta; nenhuma planilha foi criada ou alterada”. Alterações geram backup local antes de salvar; remoções exigem confirmação explícita.

## 5. Segurança e privacidade

Não coloque chaves de API no chat, no relatório ou em comandos compartilhados. O pacote não inclui `config/api_keys.json`, certificados, memória pessoal estruturada, caches ou arquivos de credenciais. A evolução do Rafael continua limitada a propostas declarativas, aprovação explícita, sandbox simulado e reversão.
