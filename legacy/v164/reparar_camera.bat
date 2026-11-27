@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo O ambiente do Rafael ainda nao existe.
    echo Execute start_mark.bat uma vez antes de reparar a camera.
    pause
    exit /b 1
)

echo ================================================
echo       REPARO DA CAMERA / OPENCV DO RAFAEL
echo ================================================
echo.
echo Este procedimento remove apenas variantes conflitantes do OpenCV
echo e instala o opencv-python. O audio e o microfone nao serao alterados.
echo.
set "MARK_PROFILE=L"
set "RAFAEL_REPAIR_VISION=1"
call start_mark.bat
set "EXIT_CODE=%errorlevel%"
endlocal & exit /b %EXIT_CODE%
