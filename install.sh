#!/usr/bin/env bash
echo "=== Instalando o Jarvis (Linux/macOS) ==="
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
if [ -f requirements-vision.txt ]; then
    pip install -r requirements-vision.txt
fi
python3 -m playwright install
echo "=== Instalacao concluida com sucesso! ==="
echo "Configure seu arquivo .env com suas chaves de API e execute: source .venv/bin/activate && python main.py"
