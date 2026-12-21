#!/usr/bin/env python3
"""Script de backup total do Jarvis (portátil Windows/Linux)."""

from __future__ import annotations

import shutil
from pathlib import Path


def main() -> None:
    source_dir = Path(__file__).resolve().parent
    backup_dir = source_dir.parent / "Jarvis_Backup_Total"

    if backup_dir.exists():
        shutil.rmtree(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== Iniciando backup total do Jarvis para: {backup_dir} ===")

    items_to_copy = [
        ".env",
        "memory.json",
        "reminders.json",
        "credentials.json",
        "token.json",
        "voiceprints",
        "providers.json",
        "jarvis",
        "tests",
        "sistema_organizador",
        "plugins",
        "main.py",
        "config.py",
        "telegram_bot.py",
        "orquestrador.py",
        "requirements.txt",
        "requirements-vision.txt",
        "requirements-dev.txt",
        "install.sh",
        "install.bat",
        "install_windows.bat",
        "iniciar_jarvis.bat",
        "iniciar_jarvis_texto.bat",
        "Jarvis_Silencioso.vbs",
        "README.md",
        "RELATORIO-JARVIS-V3.md",
        "HISTORICO-SESSAO.md",
        "METODOLOGIA-ATIVACAO-VOZ.md",
        "LEIA-ME-WINDOWS.md",
    ]

    for item in items_to_copy:
        src = source_dir / item
        dst = backup_dir / item
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            print(f" [ARQUIVO] Copiado: {item}")
        elif src.is_dir():
            shutil.copytree(
                src,
                dst,
                ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", ".venv"),
            )
            print(f" [PASTA] Copiada: {item}")
        else:
            print(f" [AVISO] Nao encontrado (opcional): {item}")

    zip_base = source_dir.parent / "Jarvis_Backup_Total"
    shutil.make_archive(str(zip_base), "zip", backup_dir)
    print("\n=== BACKUP CONCLUIDO COM SUCESSO! ===")
    print(f"Pasta criada: {backup_dir}")
    print(f"Arquivo compactado (.zip): {zip_base}.zip")


if __name__ == "__main__":
    main()
