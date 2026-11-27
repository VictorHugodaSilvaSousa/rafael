# Rafael v144 — Microfone Leve e Estável

## Alterações

- Substituído o caminho `sounddevice callback -> asyncio.Queue` por um ring buffer delimitado e protegido por lock.
- O callback do PortAudio não agenda mais um callback do asyncio para cada bloco de 32 ms.
- A sinalização do event loop ocorre somente na transição de fila vazia para não vazia.
- O buffer mantém ordem FIFO e descarta somente o bloco mais antigo quando chega ao limite.
- O PCM permanece em 16 kHz, mono, int16 e bloco de 512 samples.
- Adicionado contador de `input_overflow` do PortAudio para diagnóstico.
- O áudio do telefone passa pelo mesmo fast path do microfone.
- O estado de silêncio da saída continua independente da captura do microfone.

## Objetivo

Reduzir pressão sobre GIL/event loop e chamadas `call_soon_threadsafe` durante a captura, diminuindo a chance de perda de blocos quando HUD, rede e reprodução estão ocupados.

## Validação

- `py_compile` — OK
- `compileall` — OK
- `tests/test_mic_fast_path.py` — 2/2 OK

## Limitação

O teste de hardware real do microfone depende do dispositivo/driver do Windows e deve ser validado no computador de uso.
