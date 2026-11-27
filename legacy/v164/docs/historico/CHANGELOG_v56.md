# Rafael v56 — Changelog

## Objetivo

A v56 parte da base `rafaelsemtravar`, que apresentou reprodução PCM estável, e adiciona adaptação visual conservadora para PCs fracos. O caminho crítico de voz permanece isolado do otimizador.

## Alterações implementadas

A reprodução de áudio continua usando callback simples do PortAudio, `PLAYBACK_BLOCK_SIZE = 2048`, `latency="high"`, prefill de 500 ms e buffer de aproximadamente 3 segundos. O otimizador não altera fila, chunk, callback, latência, taxa PCM ou dispositivo de saída.

Foi criado `core/runtime_optimizer.py`. O módulo classifica uma fotografia local de CPU e RAM em `normal`, `degraded` ou `critical`, calcula fatores limitados para tarefas visuais e marca a política como adiada enquanto o Rafael fala. Ele não inicia worker, não instala dependência, não grava configuração e não libera memória de forma agressiva.

A UI agora aplica a política apenas a intervalos de animação, métricas, câmera e reconhecimento facial. Em uso elevado, a câmera reduz a frequência de captura e reconhecimento em vez de ser encerrada abruptamente. Quando a fala está ativa, qualquer ajuste visual pendente espera o fim da reprodução.

A proteção existente do microfone foi preservada: enquanto `JarvisLive._is_speaking` está ativo, o callback do microfone não encaminha blocos para o Gemini. A HUD e as métricas continuam reduzidas durante `SPEAKING`, e o log conclui a animação em bloco.

Foram adicionados testes unitários para os limites do otimizador e para a garantia de que a política visual declara a preservação integral do pipeline PCM.

## O que não foi alterado

O sistema não altera clocks de CPU/GPU, não encerra processos, não pausa a câmera sem critério e não modifica automaticamente o arquivo de configuração. O perfil Auto/Lite, os workers opcionais desligados por padrão e as confirmações de ações mutáveis permanecem válidos.

## Distribuição

O pacote de execução da v56 deve excluir `__pycache__`, arquivos `.pyc` e relatórios históricos de versões anteriores. A documentação operacional deve conter somente os documentos atuais da v56.
