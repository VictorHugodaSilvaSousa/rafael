# CHANGELOG v59 — Rafael

## Otimização de CPU sem alteração do áudio

A v59 reduz o custo visual quando a CPU ou a memória do sistema entram em nível alto. A política adaptativa agora pode pausar somente a HUD em carga crítica, desacelerar timers visuais e manter a câmera e o reconhecimento facial em intervalos maiores.

A métrica da interface também separa o uso total da CPU do uso aproximado do próprio processo do Rafael, exibindo o formato `CPU total / R` para facilitar o diagnóstico.

## Contrato preservado

Não foram alterados o callback de áudio, a fila de reprodução, o prefill, o buffer PCM, a latência, o dispositivo de áudio, a captura do microfone ou o fluxo de fala. A política nova atua somente em renderização, métricas, câmera e reconhecimento visual.

## Validação

- 302 testes aprovados.
- 15 testes direcionados de otimização, desempenho e áudio aprovados.
- Compilação aprovada.
- Auditoria estática aprovada.
- Auditoria do catálogo aprovada.

A distribuição exclui caches, dados pessoais, configuração real, documentação histórica e diretório `docs`.
