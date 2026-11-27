# RELATÓRIO OPERACIONAL v60 — Evolução Segura

## Escopo

A v60 implementa uma camada local e supervisionada de adaptação. O módulo registra observações curtas, propõe skills declarativas, simula testes, pede confirmação para ativação e permite reversão. Ele não é um agente de autoalteração irrestrita.

## Fluxo de uma evolução

O fluxo é observar, propor, testar, aprovar e ativar. A etapa de teste é apenas simulação com validação do `skill_registry`; nenhum código arbitrário é executado. A ativação exige `confirmed=true` e grava a skill somente no registro declarativo já protegido.

## Dados locais

As observações são armazenadas em `memory/evolution/state.json` quando o módulo é usado. O estado possui limites de 48 eventos, 32 observações por categoria e 240 caracteres por valor. Padrões de token, chave, senha, segredo e credencial são rejeitados. O arquivo não deve ser incluído em distribuição.

## Contratos protegidos

| Contrato | Situação |
|---|---|
| Callback PCM | Intocado |
| Fila de reprodução | Intocada |
| Prefill e buffer | Intocados |
| Latência e dispositivo de áudio | Intocados |
| Microfone e reprodução | Intocados |
| Execução de código gerado | Bloqueada |
| Shell, downloads e drivers | Bloqueados |
| Alteração automática do núcleo | Bloqueada |
| Aprovação de ativação | Obrigatória |
| Reversão | Disponível com confirmação |

## Comandos principais

A ferramenta `evolution_manager` aceita `status`, `observe`, `observations`, `propose`, `list`, `test`, `approve`, `revert` e `reset`. Alterações de skill, reversões e reset exigem confirmação explícita; consultas e simulações não exigem.

## Validação registrada

A compilação foi aprovada. A suíte completa passou com 306 testes. Os testes direcionados de evolução, skills, configuração e áudio passaram com 37 testes. A auditoria estática foi aprovada com 127 arquivos e a auditoria do catálogo foi aprovada com 63 ferramentas declaradas e 64 tratadas.

A distribuição final `Rafael_v60.zip` é verificada pelo empacotador, que registra quantidade de arquivos, tamanho e SHA-256 no arquivo externo `empacotamento_v60.txt`. O teste interno do ZIP passa, e a distribuição exclui configuração pessoal, memória pessoal estruturada, certificados, caches, diretório de documentação e históricos de versões anteriores.
