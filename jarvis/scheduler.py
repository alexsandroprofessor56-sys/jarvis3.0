"""Agendador de tarefas em segundo plano (Daemon / Scheduler) para o Jarvis.
Verifica lembretes, tarefas pendentes e evita o bloqueio de tela (anime-lock) quando o YouTube/mÃ­dia estiver tocando.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import datetime

from jarvis import reminders


def _no_window_kwargs() -> dict:
    if os.name != "nt":
        return {}
    kwargs = {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if flags:
        kwargs["creationflags"] = flags
    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        kwargs["startupinfo"] = startupinfo
    except Exception:
        pass
    return kwargs


class BackgroundScheduler:
    def __init__(self, check_interval_sec: int = 15, notify_callback=None):
        self.interval = check_interval_sec
        self.notify_callback = notify_callback
        self._thread = None
        self._stop_event = threading.Event()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _check_media_anti_idle(self):
        """Inibe o bloqueio de tela/screensaver simulando micro-atividade quando o YouTube/mÃ­dia esta tocando."""
        try:
            res = subprocess.run(["playerctl", "status"], capture_output=True, text=True, timeout=3, **_no_window_kwargs())
            status = res.stdout.strip().lower()
            if status == "playing":
                subprocess.run(["xdotool", "mousemove_relative", "--", "0", "0"], capture_output=True, **_no_window_kwargs())
        except Exception:
            pass

    def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                # Evitar bloqueio de tela se midia estiver tocando
                self._check_media_anti_idle()
            except Exception as exc:
                print(f"[scheduler] Erro no loop de agendamento: {exc}")
            
            # Aguardar o intervalo respeitando o stop event
            for _ in range(self.interval):
                if self._stop_event.is_set():
                    break
                time.sleep(1.0)

