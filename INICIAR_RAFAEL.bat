@echo off
rem ============================================================
rem  INICIAR RAFAEL  -  de dois cliques aqui para ligar o assistente
rem  (o programa de verdade fica em legacy\v164; este arquivo so abre ele)
rem ============================================================
title Iniciando o Rafael...
if not exist "%~dp0legacy\v164\start_mark.bat" (
    echo Nao achei legacy\v164\start_mark.bat nesta pasta.
    echo Pasta atual: %~dp0
    echo Abra o INICIAR_RAFAEL.bat da pasta certa:
    echo   %USERPROFILE%\Downloads\Rafael_v164_CORRECAO_TRANSPARENT_LIVE\rafael
    pause
    exit /b 1
)
cd /d "%~dp0legacy\v164"
call start_mark.bat
