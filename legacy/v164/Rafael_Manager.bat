@echo off
setlocal
cd /d "%~dp0"
set "VENV_PY=.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo O ambiente do Rafael ainda nao foi criado.
    echo Execute start_mark.bat uma vez para instalar o nucleo Lite.
    pause
    exit /b 1
)
"%VENV_PY%" rafael_manager.py %*
set "EXIT_CODE=%errorlevel%"
if "%~1"=="status" pause
if "%~1"=="modules" pause
if "%~1"=="desktop" pause
exit /b %EXIT_CODE%
