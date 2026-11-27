# Relatório operacional — Rafael v58

## Escopo

A v58 corrige dois problemas observados na base ativa `rafaelsemtravar`: a confirmação enganosa da webcam quando o OpenCV não está instalado e a rejeição de payload Live com código 1007. O objetivo foi melhorar o diagnóstico sem tornar a instalação Lite mais pesada.

## Câmera e OpenCV

A sentinela de webcam não anuncia mais sucesso imediatamente após iniciar uma thread. Antes de criar o worker, ela verifica se o OpenCV está disponível e tenta obter um frame real. Se a dependência estiver ausente ou a câmera estiver bloqueada, retorna falha controlada, mantém `running=false` e não deixa monitoramento fantasma ativo.

O caminho `screen_process` também só ativa a visualização da câmera depois que a captura foi concluída. Em caso de erro, `_vision_busy`, o frame pendente e o estado temporário da câmera são liberados. O texto local permanece disponível.

## Gemini Live 1007

A configuração padrão continua usando áudio e mantém transcrições e retomada de sessão desligadas. Se o primeiro handshake retornar 1007, o Rafael realiza uma única nova tentativa com transporte mínimo, removendo temporariamente ferramentas, transcrições e retomada. Essa tentativa não altera PCM, callback, fila, prefill, buffer ou latência.

Se o payload mínimo também for rejeitado, a voz é pausada e o Rafael permanece em modo local, sem reconexão infinita. A configuração do usuário não é modificada automaticamente.

## Validação final

| Verificação | Resultado |
|---|---|
| Compilação | Aprovada |
| Suíte pytest | 302 testes aprovados |
| Auditoria estática | Aprovada — `files=125` |
| Auditoria do catálogo | Aprovada — `declared=62; handled=63` |
| Teste direcionado de câmera e Live | 31 testes aprovados |
| Integridade do ZIP | Aprovada — 143 arquivos, 541.807 bytes |
| Pipeline de áudio | Preservado |
| Dependências pesadas | Não instaladas automaticamente |

## Limitações conhecidas

A câmera continuará indisponível no perfil Lite enquanto `opencv-python` não estiver instalado. Isso é intencional: o Rafael não deve instalar uma dependência pesada sem confirmação explícita. Para ativá-la, use o perfil de visão e instale somente com autorização do usuário.
