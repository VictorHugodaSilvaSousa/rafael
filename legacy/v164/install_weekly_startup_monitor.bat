@echo off
setlocal
cd /d "%~dp0"

echo Este comando cria uma tarefa semanal de leitura da inicializacao do Windows.
echo Ele nao remove programas automaticamente.
choice /M "Deseja agendar a verificacao semanal aos domingos as 09:00"
if errorlevel 2 exit /b 0

if not exist ".venv\Scripts\python.exe" (
    echo Execute start_mark.bat uma vez antes deste instalador.
    pause
    exit /b 1
)

schtasks /Create /SC WEEKLY /D SUN /TN "Rafael Startup Monitor" /TR "\"%CD%\.venv\Scripts\python.exe\" \"%CD%\startup_monitor_cli.py\" --compare" /ST 09:00 /F
if errorlevel 1 (
    echo Nao foi possivel criar a tarefa. Execute como usuario com permissao adequada.
    pause
    exit /b 1
)

echo Monitor semanal instalado. Para remover a tarefa, use:
echo schtasks /Delete /TN "Rafael Startup Monitor" /F
pause
