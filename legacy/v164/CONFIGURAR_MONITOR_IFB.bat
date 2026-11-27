@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente virtual nao encontrado. Execute start_mark.bat primeiro.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -c "from actions.site_change_monitor import start; print(start(60, True))"
echo.
echo Monitor IFB configurado para verificar a cada 60 minutos enquanto o Rafael estiver aberto.
pause
