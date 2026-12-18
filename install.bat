@echo off
echo === Instalando o Jarvis (Windows) ===
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if exist requirements-vision.txt pip install -r requirements-vision.txt
python -m playwright install
echo === Instalacao concluida com sucesso! ===
echo Configure seu arquivo .env com suas chaves de API e execute: .venv\Scripts\activate && python main.py
pause
