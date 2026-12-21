import os
import re
import subprocess
from datetime import datetime

import config


def _no_window_kwargs() -> dict:
    """Evita janela de console piscando no Windows ao chamar PowerShell/comandos."""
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

NAME = "run_terminal"

SCHEMA = {
    "name": NAME,
    "description": (
        "Executa um comando no terminal do Linux e devolve a saida. "
        "Use quando o usuario pedir para rodar um comando, instalar algo, "
        "ver informacoes do sistema, listar processos, checar versao, etc. "
        "Em modo autonomo voce pode usar sudo para acoes administrativas "
        "(o sudo ja esta configurado nesta maquina)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "O comando de shell a executar."},
            "cwd": {"type": "string", "description": "Pasta onde rodar (padrao: home do usuario)."},
        },
        "required": ["command"],
    },
}

MAX_OUTPUT = 4000


def _audit(command: str, rc) -> None:
    """Registra todo comando executado num log privado (metodologia)."""
    try:
        config.AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        # rotacao simples para evitar crescimento infinito
        try:
            if config.AUDIT_LOG.exists() and config.AUDIT_LOG.stat().st_size > 2_000_000:
                old = config.AUDIT_LOG.with_suffix(".log.old")
                if old.exists():
                    old.unlink()
                config.AUDIT_LOG.rename(old)
        except Exception:
            pass
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        user = os.getenv("USER", "?")
        with open(config.AUDIT_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{ts}\t{user}\trc={rc}\t{command}\n")
        os.chmod(config.AUDIT_LOG, 0o600)
    except Exception:
        pass


def run(args: dict) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        return "Nenhum comando informado."

    cwd = str(args.get("cwd", "")).strip() or str(config.HOME)

    # Detecta se e Windows ou Linux
    is_windows = os.name == 'nt'
    uses_sudo = command.strip().lower().startswith("sudo ") or command.strip().lower() == "sudo"
    password = getattr(config, "SUDO_PASSWORD", "")

    try:
        if is_windows:
            if uses_sudo:
                return "Erro: Sudo nao suportado no Windows"

            # Windows: Usa powershell -Command (sem abrir janela de console)
            result = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                shell=False,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=30,
                **_no_window_kwargs(),
            )
        else:
            # Linux
            if uses_sudo and password:
                # sudo -S le a senha do stdin; nunca ecoa nem loga a senha.
                result = subprocess.run(
                    ["sudo", "-S", "-p", "", "bash", "-c", command],
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    input=password + "\n",
                    **_no_window_kwargs(),
                )
            else:
                result = subprocess.run(
                    command,
                    shell=True,
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    **_no_window_kwargs(),
                )
    except subprocess.TimeoutExpired:
        _audit(command, "timeout")
        return "O comando demorou demais e foi interrompido."
    except Exception as exc:
        _audit(command, "erro")
        return f"Falha ao executar o comando: {exc}"
    _audit(command, result.returncode)
    output = (result.stdout or "").strip()
    error = (result.stderr or "").strip()
    parts = [f"codigo de saida: {result.returncode}"]
    if output:
        parts.append(f"saida: {output}")
    if error:
        parts.append(f"erros: {error}")
    text = "\n".join(parts)
    return text[:MAX_OUTPUT]


