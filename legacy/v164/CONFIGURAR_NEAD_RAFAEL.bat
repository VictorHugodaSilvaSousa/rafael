@echo off
setlocal
cd /d "%~dp0"
python -m pip install -r requirements-nead.txt
if errorlevel 1 exit /b 1
python -m playwright install chromium
if errorlevel 1 exit /b 1
echo.
echo Playwright do Rafael/NEAD instalado.
echo Agora execute o Rafael e diga: "configure o acesso do NEAD".
pause
