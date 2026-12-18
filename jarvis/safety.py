import os
import re

import config


def _abs(raw: str) -> str:
    raw = (raw or "").strip().replace("~", str(config.HOME))
    return os.path.abspath(os.path.expanduser(raw))


def _exists(raw: str) -> bool:
    if not raw:
        return False
    try:
        return os.path.exists(_abs(raw))
    except Exception:
        return False


def needs_confirmation(name: str, args: dict) -> tuple[bool, str]:
    if getattr(config, "AUTONOMOUS", False):
        return False, ""

    if name == "power_control":
        action = str(args.get("action", "")).strip().lower()
        if action in {"shutdown", "reboot", "suspend"}:
            label = {"shutdown": "desligar", "reboot": "reiniciar", "suspend": "suspender"}[action]
            return True, f"{label} o computador"
        return False, ""

    if name == "manage_files":
        action = str(args.get("action", "")).lower()
        path = str(args.get("path", ""))
        if action == "delete":
            return True, f"apagar {path}"
        if action == "write" and _exists(path):
            return True, f"sobrescrever o arquivo {path}"
        if action in {"move", "rename", "copy"} and _exists(str(args.get("dest", ""))):
            return True, f"sobrescrever o destino {args.get('dest', '')}"

    if name == "run_terminal":
        cmd = str(args.get("command", "")).lower()
        for pattern in config.DANGEROUS_COMMAND_PATTERNS:
            if re.search(pattern, cmd):
                return True, f"executar um comando perigoso: {args.get('command', '')}"

    if name == "google_workspace":
        action = str(args.get("action", "")).lower()
        if action in {"gmail_send", "calendar_create"}:
            return True, f"executar acao Google Workspace: {action}"

    return False, ""
