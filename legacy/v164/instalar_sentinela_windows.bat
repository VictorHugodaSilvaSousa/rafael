@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo       RAFAEL - SENTINELA LOCAL DO WINDOWS
echo ================================================
echo.
echo Este instalador adiciona apenas o suporte opcional pywin32.
echo Ele habilita eventos nativos de USB, tela/energia e area de transferencia.
echo Nenhum monitor sera iniciado automaticamente.
echo.
choice /C SN /N /M "Deseja instalar esse suporte opcional? [S/N]"
if errorlevel 2 (
  echo Instalacao cancelada.
  pause
  exit /b 0
)

if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else (
  set "PYTHON=python"
)

echo Reparando uma instalacao incompleta anterior do pywin32, se existir...
"%PYTHON%" -m pip uninstall -y pywin32 >nul 2>&1
"%PYTHON%" -m pip install --upgrade --no-cache-dir --force-reinstall -r requirements-sentinel-windows.txt
if errorlevel 1 (
  echo.
  echo ERRO: nao foi possivel instalar o suporte opcional.
  pause
  exit /b 1
)

for /f "usebackq delims=" %%I in (`"%PYTHON%" -c "import sysconfig; print(sysconfig.get_path('scripts'))"`) do set "PY_SCRIPTS=%%I"
if exist "%PY_SCRIPTS%\pywin32_postinstall.py" (
  "%PYTHON%" "%PY_SCRIPTS%\pywin32_postinstall.py" -install
  if errorlevel 1 (
    echo.
    echo ERRO: o pywin32 foi instalado, mas o registro local do Windows falhou.
    echo Execute este instalador novamente como Administrador.
    pause
    exit /b 1
  )
)

echo.
echo Suporte instalado. Abra o Rafael e ative a Sentinela somente quando desejar.
pause
