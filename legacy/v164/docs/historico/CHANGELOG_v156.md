# Rafael v156 — Live Seamless Resumption

## Correção principal
- Trata `GoAway` como aviso normal de renovação da conexão, não como falha terminal.
- Captura `session_resumption_update.new_handle` e mantém o último handle entre reconexões.
- Habilita retomada de sessão por padrão, com opt-out explícito.
- Usa `transparent=True` quando o SDK suportar o campo.
- Durante o handoff, novas mensagens deixam de usar o websocket antigo e o contexto é preservado quando o serviço permitir.
- Se um handle de retomada for rejeitado, o Rafael limpa o handle uma vez e cria uma sessão nova, evitando loop de falha.

## Áudio
- Nenhuma alteração no formato PCM, callback do microfone ou mixagem de áudio.
