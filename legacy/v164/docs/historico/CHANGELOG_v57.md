# Rafael v57 — Changelog

## Objetivo

A v57 adiciona o **Gerenciador Rafael Lite**, um controlador que inicia o núcleo atual sem manter um segundo serviço residente. O recurso foi desenhado para PCs fracos: o gerenciador executa uma ação e termina, enquanto o Rafael permanece como único processo principal.

## Alterações

Foi criado `rafael_manager.py`, com comandos para consultar o estado, iniciar, encerrar e reiniciar o núcleo. O gerenciador também lista, desativa e reativa workers opcionais para a próxima sessão.

Foi criado `Rafael_Manager.bat` para uso no Windows. Ele utiliza o ambiente virtual já instalado e não reinstala dependências nem cria uma segunda cópia do assistente.

A seleção de workers é persistida apenas em `memory/rafael_manager_state.json`. Ao iniciar o núcleo, o gerenciador envia um override temporário pela variável `RAFAEL_DISABLED_WORKERS`; o `config/api_keys.json` do usuário não é reescrito.

O núcleo passou a reconhecer apenas cinco nomes válidos: `dashboard`, `resource_monitor`, `light_automations`, `topic_monitor` e `proactive`. Nomes desconhecidos são ignorados. O override afeta somente workers opcionais e não altera o áudio.

## Contrato de estabilidade

O gerenciador não toca no callback PortAudio, na fila de reprodução, no prefill, no buffer PCM, no dispositivo de áudio ou na latência. Também não usa `shell=True`, não executa código dinâmico e não instala pacotes durante `start`, `status`, `enable` ou `disable`.

## Testes

Foram adicionados testes para filtragem de módulos, persistência atômica do estado, ambiente temporário, override seletivo e preservação dos contratos de áudio.
