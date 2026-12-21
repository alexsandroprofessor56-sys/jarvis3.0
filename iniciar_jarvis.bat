@echo off
setlocal
cd /d "%~dp0"

set "FFBIN=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin"
if exist "%FFBIN%" set "PATH=%FFBIN%;%PATH%"
set "PYTHONIOENCODING=utf-8"

if not exist ".venv\Scripts\pythonw.exe" (
  echo [ERRO] Ambiente virtual nao encontrado. Rode install_windows.bat primeiro.
  pause
  exit /b 1
)

start "" /b ".venv\Scripts\pythonw.exe" main.py --gui
