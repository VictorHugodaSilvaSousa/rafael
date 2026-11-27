# Rafael v156 — Reconexão Live sem perder o contexto

A mensagem `GoAway` agora é tratada como um aviso de renovação da conexão. O servidor informa `time_left`; o Rafael captura o `session_resumption_update` e reutiliza o último `new_handle` na próxima conexão.

Isso evita que uma renovação normal do WebSocket apareça como uma queda completa para modo local. A retomada depende do serviço disponibilizar um handle resumível; quando não for possível retomar, o Rafael faz uma conexão nova de forma controlada.

O pipeline PCM/microfone existente não foi alterado.
