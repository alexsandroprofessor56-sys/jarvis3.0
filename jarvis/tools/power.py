import os
import subprocess
import sys

NAME = "power_control"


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

SCHEMA = {
    "name": NAME,
    "description": (
        "Acoes de energia do computador. Acoes: shutdown (desligar), "
        "reboot (reiniciar), suspend (suspender), lock (bloquear a tela). "
        "Acoes de desligar/reiniciar/suspender SEMPRE exigem confirmacao do usuario antes."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "shutdown | reboot | suspend | lock"},
        },
        "required": ["action"],
    },
}

IS_WINDOWS = os.name == "nt" or sys.platform == "win32"


def _try(commands: list) -> str:
    last_error = "nenhum comando disponivel"
    for argv in commands:
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=10, **_no_window_kwargs())
            if result.returncode == 0:
                return f"Comando enviado: {' '.join(argv)}."
            last_error = (result.stderr or result.stdout or "").strip() or f"codigo {result.returncode}"
        except FileNotFoundError:
            continue
        except Exception as exc:
            last_error = str(exc)
    return f"Falha ao executar a acao: {last_error}"


def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()

    if IS_WINDOWS:
        if action == "shutdown":
            return _try([["shutdown", "/s", "/t", "1"]])
        if action == "reboot":
            return _try([["shutdown", "/r", "/t", "1"]])
        if action == "suspend":
            return _try([["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]])
        if action == "lock":
            return _try([["rundll32.exe", "user32.dll,LockWorkStation"]])
        return f"Acao de energia desconhecida: {action}"

    if action == "shutdown":
        commands = [["systemctl", "poweroff"], ["loginctl", "poweroff"]]
        return _try(commands)
    if action == "reboot":
        commands = [["systemctl", "reboot"], ["loginctl", "reboot"]]
        return _try(commands)
    if action == "suspend":
        commands = [["systemctl", "suspend"], ["loginctl", "suspend"]]
        return _try(commands)
    if action == "lock":
        commands = [
            ["loginctl", "lock-session"],
            ["xdg-screensaver", "lock"],
            ["dm-tool", "lock"],
        ]
        return _try(commands)

    return f"Acao de energia desconhecida: {action}"

