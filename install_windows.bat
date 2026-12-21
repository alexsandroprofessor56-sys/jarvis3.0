@echo off
setlocal
cd /d "%~dp0"

echo === Instalando o Jarvis no Windows ===

where py >nul 2>nul
if errorlevel 1 (
  echo [ERRO] Python Launcher ^(py^) nao encontrado. Instale Python 3.11+.
  pause
  exit /b 1
)

py -3 -m venv .venv --clear
if errorlevel 1 (
  echo [ERRO] Falha ao criar .venv. Verifique sua instalacao do Python.
  pause
  exit /b 1
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
python -m pip install -r requirements-vision.txt
python -m pip install -r requirements-dev.txt
python -m pip install pycaw
python -m playwright install

echo.
echo === Instalacao concluida ===
echo.
echo PROXIMOS PASSOS:
echo 1. Copie .env.example para .env
echo 2. Edite .env e coloque SUAS chaves de API
echo 3. Rode iniciar_jarvis_texto.bat para comecar
echo.
pause