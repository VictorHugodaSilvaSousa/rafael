@echo off
rem Instalador do Rafael: dois cliques neste arquivo.
rem Executa o install.ps1 desta pasta (a liberacao vale so para este comando).
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
