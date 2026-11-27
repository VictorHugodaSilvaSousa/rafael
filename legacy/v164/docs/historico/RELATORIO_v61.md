# RELATÓRIO OPERACIONAL v61 — Atalho do Windows e planilhas

## Escopo

A v61 finaliza duas melhorias solicitadas para o uso diário do Rafael: iniciar o Gerenciador Rafael Lite diretamente pela Área de Trabalho do Windows e tornar inequívoca a diferença entre **criar uma planilha nova** e **carregar um arquivo XLSX existente**.

## Atalho da Área de Trabalho

O comando `desktop add --confirm` localiza a pasta comum `Desktop` ou `Área de Trabalho`, cria somente o atalho `Rafael - Iniciar.lnk` e configura o atalho para executar `Rafael_Manager.bat start`. O diretório de trabalho do atalho é o diretório do projeto, evitando dependência do diretório atual do Windows.

O atalho é criado com o mecanismo COM do Windows por meio do PowerShell. O Python não usa `shell=True` e passa os caminhos por variáveis de ambiente. A remoção é limitada ao nome exato do atalho criado pelo Gerenciador Rafael Lite. Sem `--confirm`, criação e remoção são recusadas.

## Planilhas de alunos

A ferramenta `student_spreadsheet` possui operações separadas. `create` é reservado para uma nova planilha; se o caminho já existir, a operação não sobrescreve o arquivo e retorna uma exigência de confirmação. `info` ou `status` carrega uma planilha existente para consulta, sem criar ou modificar o arquivo. `list` e `find` consultam registros; `add` e `update` alteram dados com backup; `remove` exige confirmação explícita.

Além da mensagem retornada pela ferramenta, o catálogo agora orienta o modelo a usar `info` quando o arquivo foi carregado, arrastado ou selecionado na interface. Assim, o anúncio correto para o arquivo existente é “planilha existente carregada”, e não “planilha criada”.

## Comandos verificados

```bat
Rafael_Manager.bat desktop status
Rafael_Manager.bat desktop add --confirm
Rafael_Manager.bat desktop remove --confirm
Rafael_Manager.bat status
Rafael_Manager.bat start
Rafael_Manager.bat stop
```

No primeiro uso, execute `desktop status`. Depois, execute `desktop add --confirm` somente se quiser criar o atalho. Para remover o atalho criado pelo Rafael, use `desktop remove --confirm`.

## Desempenho e contratos protegidos

| Item | Estado |
|---|---|
| Áudio PCM e callback | Preservados sem alteração |
| Workers opcionais | Desligados por padrão |
| Configuração pessoal e chaves | Fora do pacote distribuído |
| Memória local pessoal | Fora do pacote distribuído |
| Execução de código gerado | Bloqueada |
| Alteração destrutiva de planilha | Backup e confirmação quando aplicável |
| Atalho da Área de Trabalho | Somente Windows; confirmação obrigatória |
| Evolução automática irrestrita | Não permitida |

## Validação

A versão foi compilada com sucesso. A suíte completa passou com **314 testes**. A auditoria estática foi aprovada com 127 arquivos e a auditoria AST do catálogo foi aprovada com 63 ferramentas declaradas e 64 tratadas. O empacotador também verifica os arquivos obrigatórios, a ausência de segredos e a integridade do ZIP.
