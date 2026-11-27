@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"
set "CONFIG=config\api_keys.json"
set "TEMPLATE=config\api_keys.example.json"

rem Auto e o padrao. O override vale somente durante esta execucao.
if not defined MARK_PROFILE set "MARK_PROFILE=A"
if /I "!MARK_PROFILE!"=="F" (
    set "RAFAEL_PROFILE_OVERRIDE=full"
) else if /I "!MARK_PROFILE!"=="L" (
    set "RAFAEL_PROFILE_OVERRIDE=lite"
) else (
    set "MARK_PROFILE=A"
    set "RAFAEL_PROFILE_OVERRIDE=auto"
)

 title MARK L - Assistente Rafael
 color 0B
 echo.
 echo ================================================
 echo             MARK L - ASSISTENTE RAFAEL
 echo ================================================
 echo.

if not exist "%VENV_PY%" (
    echo [1/4] Criando ambiente virtual Python...
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        where python >nul 2>&1
        if errorlevel 1 (
            echo ERRO: Python 3.11 ou 3.12 nao foi encontrado.
            echo Instale Python em https://www.python.org/downloads/windows/
            echo Marque a opcao "Add Python to PATH" durante a instalacao.
            if not defined RAFAEL_HIDDEN pause
            exit /b 1
        )
        python -m venv .venv
    )
    if errorlevel 1 (
        echo ERRO: nao foi possivel criar o ambiente virtual.
        if not defined RAFAEL_HIDDEN pause
        exit /b 1
    )
) else (
    echo [1/4] Ambiente virtual encontrado.
)

if not exist ".venv\.mark-installed" (
    echo [2/4] Instalando dependencias pela primeira vez...
    echo.
    rem Auto detecta o hardware em tempo de execucao e instala somente o nucleo Lite.
    rem Full continua disponivel manualmente com: set MARK_PROFILE=F && start_mark.bat
    if /I "!MARK_PROFILE!"=="F" (
        set "REQ_FILE=requirements.txt"
        echo Perfil Full selecionado. Solicitado manualmente.
    ) else if /I "!MARK_PROFILE!"=="L" (
        set "REQ_FILE=requirements-lite.txt"
        echo Perfil Lite selecionado. Solicitado manualmente.
    ) else (
        set "REQ_FILE=requirements-lite.txt"
        echo Perfil Automatico selecionado; o Rafael ajustara os limites ao iniciar.
    )
    if not exist "!REQ_FILE!" (
        echo ERRO: arquivo de dependencias nao encontrado: !REQ_FILE!
        goto :install_error
    )
    rem Atualizar pip é opcional: evita uma conexão extra e acelera PCs fracos/offline.
    if /I "!RAFAEL_UPDATE_PIP!"=="1" (
        echo Atualizando pip porque RAFAEL_UPDATE_PIP=1...
        "%VENV_PY%" -m pip install --upgrade pip --disable-pip-version-check
        if errorlevel 1 (
            echo AVISO: nao foi possivel atualizar pip; continuando com a versao instalada.
        )
    ) else (
        echo Atualizacao de pip ignorada; use set RAFAEL_UPDATE_PIP=1 se necessario.
    )
    "%VENV_PY%" -m pip install -r "!REQ_FILE!" --disable-pip-version-check
    if errorlevel 1 goto :install_error
    if /I "!MARK_PROFILE!"=="F" (
        if not exist "requirements-vision.txt" (
            echo ERRO: arquivo de dependencias de visao nao encontrado.
            goto :install_error
        )
        echo Instalando extras de visao Full...
        "%VENV_PY%" -m pip install -r "requirements-vision.txt"
        if errorlevel 1 goto :install_error
        type nul > ".venv\.mark-vision-installed"
    )
    type nul > ".venv\.mark-installed"
) else (
    echo [2/4] Dependencias ja instaladas.
    if /I "!MARK_PROFILE!"=="F" if not exist ".venv\.mark-vision-installed" (
        echo Atualizando a instalacao para o perfil Full...
        if not exist "requirements.txt" (
            echo ERRO: arquivo Full nao encontrado.
            goto :install_error
        )
        "%VENV_PY%" -m pip install -r "requirements.txt"
        if errorlevel 1 goto :install_error
        if not exist "requirements-vision.txt" (
            echo ERRO: arquivo de dependencias de visao nao encontrado.
            goto :install_error
        )
        echo Instalando extras de visao solicitados...
        "%VENV_PY%" -m pip install -r "requirements-vision.txt"
        if errorlevel 1 goto :install_error
        type nul > ".venv\.mark-vision-installed"
    )
)

if /I "!RAFAEL_REPAIR_VISION!"=="1" (
    echo Reparando somente o suporte de camera/OpenCV...
    echo Removendo variantes conflitantes do OpenCV, se existirem...
    "%VENV_PY%" -m pip uninstall -y opencv-python-headless opencv-contrib-python-headless opencv-contrib-python --disable-pip-version-check
    "%VENV_PY%" -m pip install --force-reinstall --no-cache-dir opencv-python --disable-pip-version-check
    if errorlevel 1 goto :vision_repair_error
    echo OpenCV reparado. O Rafael sera reiniciado para recarregar o cv2.
)

if not exist "%CONFIG%" (
    if exist "%TEMPLATE%" (
        copy /Y "%TEMPLATE%" "%CONFIG%" >nul
        echo [3/4] Configuracao criada em %CONFIG%.
        echo Backend local padrao: Ollama em http://localhost:11434.
        echo A voz Gemini permanece opcional ate que gemini_api_key seja configurada.
    ) else (
        echo ERRO: arquivo de modelo %TEMPLATE% nao foi encontrado.
        if not defined RAFAEL_HIDDEN pause
        exit /b 1
    )
)

set "PROVIDER="
for /f "tokens=2 delims=:," %%A in ('findstr /I "llm_provider" "%CONFIG%"') do set "PROVIDER=%%~A"
set "PROVIDER=%PROVIDER: =%"

if /I "%PROVIDER%"=="ollama" goto :config_ok
if /I "%PROVIDER%"=="openai" goto :config_ok
if /I "%PROVIDER%"=="lmstudio" goto :config_ok
if /I "%PROVIDER%"=="localai" goto :config_ok
if /I "%PROVIDER%"=="jan" goto :config_ok
if /I "%PROVIDER%"=="llamacpp" goto :config_ok

findstr /C:"COLE_SUA_CHAVE_GEMINI_AQUI" "%CONFIG%" >nul 2>&1
if not errorlevel 1 (
    echo [3/4] A chave do Gemini ainda nao foi configurada.
    echo Edite %CONFIG% e substitua COLE_SUA_CHAVE_GEMINI_AQUI pela sua chave.
    if not defined RAFAEL_HIDDEN pause
    exit /b 0
)

:config_ok
echo [3/4] Configuracao encontrada.
if /I "%PROVIDER%"=="ollama" echo        Backend local: Ollama. A voz ao vivo Gemini ainda requer chave remota nesta versao.
if /I "%PROVIDER%"=="openai" echo        Backend local: OpenAI-compativel. A voz ao vivo Gemini ainda requer chave remota nesta versao.

if not exist "memory\__init__.py" (
    echo ERRO: pacote incompleto; memory\__init__.py nao foi encontrado.
    echo Extraia novamente o ZIP completo da v76 sem remover a pasta memory.
    if not defined RAFAEL_HIDDEN pause
    exit /b 1
)
if not exist "memory\memory_manager.py" (
    echo ERRO: pacote incompleto; memory\memory_manager.py nao foi encontrado.
    echo Extraia novamente o ZIP completo da v76 sem remover a pasta memory.
    if not defined RAFAEL_HIDDEN pause
    exit /b 1
)
if not exist "core\prompt.txt" (
    echo ERRO: pacote incompleto; core\prompt.txt nao foi encontrado.
    echo Extraia novamente o ZIP completo da v76.
    if not defined RAFAEL_HIDDEN pause
    exit /b 1
)

echo [4/4] Iniciando o assistente com a voz configurada...
if /I "!MARK_PROFILE!"=="F" echo        Extras de visao habilitados quando instalados.
if /I "!MARK_PROFILE!"=="L" echo        Perfil Lite manual ativo; visao e MediaPipe permanecem opcionais.
if /I "!MARK_PROFILE!"=="A" echo        Perfil Automatico ativo; o nucleo Lite e ajustado ao hardware.
"%VENV_PY%" main.py
set "EXIT_CODE=%errorlevel%"
echo.
echo O assistente foi encerrado com codigo %EXIT_CODE%.
if not defined RAFAEL_HIDDEN pause
exit /b %EXIT_CODE%

:vision_repair_error
echo ERRO: nao foi possivel reparar o OpenCV.
echo Verifique a internet, o Python da venv e se outro processo esta usando a camera.
if not defined RAFAEL_HIDDEN pause
exit /b 1

:install_error
echo ERRO: falha ao instalar as dependencias.
echo Verifique sua conexao com a internet e execute novamente.
if not defined RAFAEL_HIDDEN pause
exit /b 1
