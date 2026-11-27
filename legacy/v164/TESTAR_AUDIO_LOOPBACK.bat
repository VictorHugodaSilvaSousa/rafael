@echo off
setlocal
cd /d "%~dp0"
python -c "from actions.system_audio_capture import system_audio_control; import json; print(json.dumps(system_audio_control('devices'), ensure_ascii=False, indent=2))"
pause
