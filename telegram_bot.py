#!/usr/bin/env python3
"""Bot do Telegram para o Jarvis.

Permite interagir com o Jarvis via Telegram (mensagens de texto),
usando o cérebro e todas as tools (terminal, arquivos, web, Google Workspace, lembretes, memória).

Uso:
  1. Defina TELEGRAM_BOT_TOKEN e opcionalmente TELEGRAM_ALLOWED_USERS no .env
  2. Rode: python telegram_bot.py
"""

from __future__ import annotations

import os
import time
import requests
from pathlib import Path

# Carrega .env do projeto Jarvis
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED_USERS = [u.strip() for u in os.getenv("TELEGRAM_ALLOWED_USERS", "").split(",") if u.strip()]

API_URL = f"https://api.telegram.org/bot{TOKEN}"


def send_message(chat_id: int | str, text: str) -> None:
    if not TOKEN:
        return
    url = f"{API_URL}/sendMessage"
    # divide mensagens longas
    for i in range(0, len(text), 4000):
        chunk = text[i:i+4000]
        try:
            requests.post(url, json={"chat_id": chat_id, "text": chunk}, timeout=15)
        except Exception as exc:
            print(f"[telegram] erro ao enviar mensagem: {exc}")


def main():
    if not TOKEN:
        print("[telegram] ERRO: TELEGRAM_BOT_TOKEN nao configurado no .env")
        print("Adicione TELEGRAM_BOT_TOKEN=seu_token_aqui no Projetos/Jarvis/jarvis/.env")
        return

    print("=== Jarvis Telegram Bot iniciado ===")
    from jarvis.brain import Jarvis

    # No Telegram, confirmacoes de acoes sensiveis podem ser aprovadas automaticamente
    # ou tratadas. Aqui aprovamos automaticamente (ou voce pode ajustar se preferir).
    jarvis = Jarvis(confirm=lambda q: True)

    offset = 0
    while True:
        try:
            resp = requests.get(
                f"{API_URL}/getUpdates",
                params={"offset": offset, "timeout": 30},
                timeout=35,
            )
            if resp.status_code != 200:
                time.sleep(3)
                continue
            data = resp.json()
            if not data.get("ok"):
                time.sleep(3)
                continue

            for update in data.get("result", []):
                offset = update["update_id"] + 1
                msg = update.get("message") or update.get("edited_message")
                if not msg:
                    continue

                chat = msg.get("chat", {})
                chat_id = chat.get("id")
                user = msg.get("from", {})
                user_id = str(user.get("id", ""))
                username = user.get("username", user.get("first_name", "user"))
                text = (msg.get("text") or "").strip()

                if not text or not chat_id:
                    continue

                print(f"[telegram] Mensagem recebida de @{username} (ID: {user_id}): {text}", flush=True)

                if ALLOWED_USERS and user_id not in ALLOWED_USERS and username not in ALLOWED_USERS:
                    print(f"[telegram] ACESSO NEGADO para user_id={user_id} username={username}. (Adicione este ID no .env se necessario)", flush=True)
                    send_message(chat_id, f"Acesso nao autorizado. Seu ID do Telegram e: {user_id}")
                    continue

                print(f"[telegram] @{username} ({user_id}): {text}", flush=True)

                if text.lower() in ("/start", "/help"):
                    send_message(
                        chat_id,
                        "Olá! Sou o J.A.R.V.I.S conectado ao seu computador.\n"
                        "Envie qualquer pedido ou comando (pesquisa web, e-mail, agenda, terminal, arquivos, lembretes).\n"
                        "Digite /reset para reiniciar a conversa."
                    )
                    continue

                if text.lower() == "/reset":
                    jarvis.reset()
                    send_message(chat_id, "Conversa reiniciada.")
                    continue

                # Processa via cérebro do Jarvis
                try:
                    reply = jarvis.respond(text)
                    if not reply:
                        reply = "Pronto."
                except Exception as exc:
                    reply = f"Tive um problema ao processar: {exc}"

                send_message(chat_id, reply)

        except KeyboardInterrupt:
            print("\n[telegram] Bot encerrado pelo usuario.")
            break
        except Exception as exc:
            print(f"[telegram] erro no loop: {exc}")
            time.sleep(5)


if __name__ == "__main__":
    main()
