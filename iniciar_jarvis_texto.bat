@echo off
setlocal
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"

if not exist ".venv\Scripts\python.exe" (
  echo [ERRO] Ambiente virtual nao encontrado. Rode install_windows.bat primeiro.
  pause
  exit /b 1
)

echo Jarvis modo texto. Digite "sair" para encerrar.
.venv\Scripts\python.exe main.py --text
pause
