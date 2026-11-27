# Comandos do Rafael v58

## Diagnóstico da câmera

Para consultar a sentinela sem iniciar a câmera, use:

```text
Rafael, status da câmera
```

Para iniciar o monitoramento, a ação continua exigindo confirmação explícita:

```text
Rafael, iniciar sentinela da webcam
```

Se o OpenCV não estiver instalado, a resposta correta será informar que a câmera não foi ativada. A mensagem não deve dizer que o monitoramento está ativo.

## Instalação opcional de visão

A instalação de visão não é feita automaticamente no perfil Lite. Depois de confirmar que deseja adicionar o recurso, no Windows execute na pasta do Rafael:

```bat
.venv\Scripts\python.exe -m pip install opencv-python
```

Para a captura de tela, instale também as dependências do perfil de visão somente se for necessário:

```bat
.venv\Scripts\python.exe -m pip install -r requirements-vision.txt
```

Depois reinicie o Rafael. Se o PC for fraco, mantenha a câmera desligada quando ela não estiver sendo usada.

## Gemini Live 1007

Quando o primeiro payload Live for rejeitado, o Rafael fará apenas uma tentativa de compatibilidade sem ferramentas, transcrições e retomada de sessão. O áudio PCM não é alterado nessa tentativa.

Se aparecer a mensagem de payload mínimo rejeitado, verifique:

```text
1. se o modelo Live configurado é compatível com o projeto;
2. se a API e o acesso ao Live estão habilitados;
3. se a versão do SDK Gemini está instalada de acordo com requirements-lite.txt;
4. se live_transcriptions e live_session_resumption permanecem false ou ausentes;
5. se o modo local de texto continua respondendo.
```

Não cole a chave da API no chat nem em relatórios. O fallback não altera o arquivo de configuração e não tenta reconectar indefinidamente.

## Testes locais

```bat
cd Mark-L-main
python -m compileall -q .
set QT_QPA_PLATFORM=offscreen
set PYTHONPATH=.
python -m pytest -q
```

Para testar apenas as correções:

```bat
python -m pytest -q tests\test_security_sentinel.py tests\test_setup_config.py tests\test_live_error_classification.py
```
