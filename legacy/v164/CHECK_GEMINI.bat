@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo      DIAGNOSTICO DO GEMINI - RAFAEL
 echo ================================================
echo.
if not exist "config\api_keys.json" (
  echo [ERRO] Nao encontrei config\api_keys.json nesta pasta.
  echo Pasta atual: %CD%
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import json; from pathlib import Path; p=Path('config/api_keys.json'); d=json.loads(p.read_text(encoding='utf-8-sig')); k=str(d.get('gemini_api_key','')).strip(); print('Arquivo:', p.resolve()); print('Chave presente:', bool(k) and k != 'COLE_SUA_CHAVE_GEMINI_AQUI'); print('Modelo Live:', d.get('live_model','gemini-3.1-flash-live-preview'));"
if errorlevel 1 echo [AVISO] O ambiente virtual ainda nao foi criado. Execute start_mark.bat primeiro.
echo.
echo Nao exibe a chave por seguranca.
pause
