# Relatório operacional — Rafael v57

## Base

A v57 usa a base ativa `rafaelsemtravar`, que continua sendo o núcleo de voz e áudio. A v56 anterior permanece disponível como referência no histórico do projeto.

## Arquitetura

O Gerenciador Rafael Lite não é um daemon e não fica consumindo CPU/RAM enquanto o Rafael está em execução. Ele é um controlador de curta duração. Ao receber `start`, cria somente o processo principal; ao receber `status`, `modules`, `enable`, `disable`, `reset`, `stop` ou `restart`, executa a operação e termina.

| Componente | Função | Fica residente? |
|---|---|---:|
| `main.py` | Núcleo de voz, texto e comandos | Sim, durante o uso |
| `rafael_manager.py` | Controle de início, parada e workers | Não |
| `Rafael_Manager.bat` | Atalho Windows para o gerenciador | Não |
| `memory/rafael_manager_state.json` | Preferências pequenas de workers | Não é processo |

## Workers controláveis

| Nome | Estado padrão | Efeito do `disable` |
|---|---:|---|
| `dashboard` | Desligado | Impede o dashboard nesta sessão |
| `resource_monitor` | Desligado | Impede alertas contínuos de recursos |
| `light_automations` | Desligado | Impede automações leves periódicas |
| `topic_monitor` | Desligado | Impede monitoramento periódico de tópicos |
| `proactive` | Desligado | Impede ações proativas |

A alteração entra na próxima inicialização. O estado é validado por uma lista fechada e salvo de forma atômica. A configuração principal não é alterada.

## Proteção do áudio

O Gerenciador Lite não pode alterar `PLAYBACK_BLOCK_SIZE`, `PLAYBACK_QUEUE_MAX`, prefill, buffer, callback, latência, dispositivo de saída ou o bloqueio do microfone durante fala. O override de sessão afeta exclusivamente os cinco workers opcionais.

## Validação

- Suíte completa: **300 testes passaram em 3,95 s**.
- Compilação: aprovada.
- Auditoria estática: **aprovada**, `files=125`.
- Auditoria do catálogo: **aprovada**, `declared=62; handled=63`.
- Teste manual do gerenciador: `modules` e `status` executados sem iniciar o núcleo.
- Pacote v57: **aprovado**, 143 arquivos; tamanho e SHA-256 definitivos registrados em `empacotamento_v57.txt`.
- Integridade ZIP: aprovada com `testzip()`.
- Histórico de documentação anterior, caches e dados pessoais: excluídos do pacote distribuível.
