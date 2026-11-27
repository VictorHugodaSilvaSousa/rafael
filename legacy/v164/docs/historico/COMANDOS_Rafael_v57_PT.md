# Rafael v57 — Gerenciador Lite e comandos

## Uso recomendado no Windows

Execute `start_mark.bat` uma vez para criar o ambiente e instalar o núcleo Lite. Depois, use `Rafael_Manager.bat` para controlar o Rafael sem abrir várias cópias.

| Comando | Resultado |
|---|---|
| `Rafael_Manager.bat start` | Inicia o núcleo do Rafael e encerra o gerenciador |
| `Rafael_Manager.bat status` | Mostra se o núcleo está ativo e quais workers estão desativados |
| `Rafael_Manager.bat stop` | Encerra o núcleo ativo |
| `Rafael_Manager.bat restart` | Encerra e inicia novamente o núcleo |
| `Rafael_Manager.bat modules` | Lista os workers opcionais controláveis |
| `Rafael_Manager.bat disable dashboard` | Desativa o dashboard na próxima sessão |
| `Rafael_Manager.bat disable resource_monitor` | Desativa alertas contínuos de recursos na próxima sessão |
| `Rafael_Manager.bat disable light_automations` | Desativa automações periódicas na próxima sessão |
| `Rafael_Manager.bat disable topic_monitor` | Desativa o monitor de tópicos na próxima sessão |
| `Rafael_Manager.bat disable proactive` | Desativa ações proativas na próxima sessão |
| `Rafael_Manager.bat enable NOME` | Reativa o worker escolhido na próxima sessão |
| `Rafael_Manager.bat reset` | Remove todos os overrides e volta à configuração normal |

O comando `disable` não apaga a funcionalidade; ele apenas impede o worker opcional de iniciar na próxima sessão. A alteração não muda `config/api_keys.json` e não mexe na voz.

## Exemplo para deixar o núcleo no modo mais leve

```bat
Rafael_Manager.bat disable dashboard
Rafael_Manager.bat disable resource_monitor
Rafael_Manager.bat disable light_automations
Rafael_Manager.bat disable topic_monitor
Rafael_Manager.bat disable proactive
Rafael_Manager.bat start
```

Depois, confirme com:

```bat
Rafael_Manager.bat status
```

## Reiniciar o comportamento normal

```bat
Rafael_Manager.bat reset
Rafael_Manager.bat restart
```

## Observações importantes

O Gerenciador Lite não fica aberto em segundo plano. Ele executa o comando e termina, deixando apenas o núcleo do Rafael ativo. A câmera, visão, planilhas, pesquisa profunda e outras tarefas pesadas continuam sob demanda; elas não são iniciadas pelo gerenciador automaticamente.

O sistema não instala dependências através desses comandos, não usa execução dinâmica e não altera clocks do computador. Para instalar extras, use o fluxo explícito do `start_mark.bat` e confirme a instalação quando solicitado.
