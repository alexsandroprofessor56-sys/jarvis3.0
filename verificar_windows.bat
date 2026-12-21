@echo off
setlocal
cd /d "%~dp0"

set "FFBIN=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin"
if exist "%FFBIN%" set "PATH=%FFBIN%;%PATH%"
set "PYTHONIOENCODING=utf-8"

if not exist ".venv\Scripts\python.exe" (
  echo [ERRO] Ambiente virtual nao encontrado. Rode install_windows.bat primeiro.
  pause
  exit /b 1
)

.venv\Scripts\python.exe check_env.py
.venv\Scripts\python.exe -m pytest -q
pause
