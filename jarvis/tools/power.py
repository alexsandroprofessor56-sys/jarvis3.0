import subprocess

NAME = "power_control"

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


def _try(commands: list) -> str:
    last_error = "nenhum comando disponivel"
    for argv in commands:
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=10)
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

    if action == "shutdown":
        return _try([["systemctl", "poweroff"], ["loginctl", "poweroff"]])
    if action == "reboot":
        return _try([["systemctl", "reboot"], ["loginctl", "reboot"]])
    if action == "suspend":
        return _try([["systemctl", "suspend"], ["loginctl", "suspend"]])
    if action == "lock":
        return _try([
            ["loginctl", "lock-session"],
            ["xdg-screensaver", "lock"],
            ["dm-tool", "lock"],
        ])

    return f"Acao de energia desconhecida: {action}"
