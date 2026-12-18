import shutil
from pathlib import Path

import config

NAME = "manage_files"

SCHEMA = {
    "name": NAME,
    "description": (
        "Gerencia arquivos e pastas dentro da pasta pessoal do usuario. "
        "Acoes: list (listar), read (ler texto), write (escrever/criar arquivo), "
        "create_dir (criar pasta), move, copy, rename, delete (apagar, exige confirmacao), "
        "find (buscar por nome), disk_usage (espaco em disco)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "list | read | write | create_dir | move | copy | rename | delete | find | disk_usage",
            },
            "path": {"type": "string", "description": "Caminho do arquivo ou pasta (aceita ~)."},
            "dest": {"type": "string", "description": "Destino, para move/copy/rename."},
            "content": {"type": "string", "description": "Conteudo, para write."},
            "pattern": {"type": "string", "description": "Padrao de nome, para find (ex.: *.pdf)."},
        },
        "required": ["action"],
    },
}

MAX_READ = 4000


def _resolve(raw: str) -> Path:
    raw = (raw or "").strip().replace("~", str(config.HOME))
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = config.HOME / path
    resolved = path.resolve()
    home = config.HOME.resolve()
    if home != resolved and home not in resolved.parents:
        raise ValueError("acesso fora da pasta pessoal nao e permitido")
    return resolved


def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()
    try:
        if action == "disk_usage":
            usage = shutil.disk_usage(str(config.HOME))
            free_gb = usage.free / (1024 ** 3)
            total_gb = usage.total / (1024 ** 3)
            return f"Disco: {free_gb:.1f} GB livres de {total_gb:.1f} GB."

        if action == "find":
            base = _resolve(str(args.get("path", "~")))
            pattern = str(args.get("pattern", "*")).strip() or "*"
            matches = []
            try:
                for p in base.rglob(pattern):
                    try:
                        matches.append(str(p.relative_to(config.HOME)))
                    except (ValueError, OSError):
                        continue
                    if len(matches) >= 50:
                        break
            except (PermissionError, OSError):
                pass
            return "Encontrados: " + ", ".join(matches) if matches else "Nenhum arquivo encontrado."

        path = _resolve(str(args.get("path", "")))

        if action == "list":
            if not path.exists():
                return f"Nao existe: {path}"
            if path.is_file():
                return f"{path.name} ({path.stat().st_size} bytes)"
            items = sorted(p.name + ("/" if p.is_dir() else "") for p in path.iterdir())
            return "Conteudo de " + str(path) + ":\n" + "\n".join(items[:100])

        if action == "read":
            if not path.is_file():
                return f"Arquivo nao encontrado: {path}"
            return path.read_text(encoding="utf-8", errors="replace")[:MAX_READ]

        if action == "write":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(args.get("content", "")), encoding="utf-8")
            return f"Arquivo escrito: {path}"

        if action == "create_dir":
            path.mkdir(parents=True, exist_ok=True)
            return f"Pasta criada: {path}"

        if action in {"move", "copy", "rename"}:
            dest = _resolve(str(args.get("dest", "")))
            dest.parent.mkdir(parents=True, exist_ok=True)
            if action == "move":
                shutil.move(str(path), str(dest))
            elif action == "copy":
                if path.is_dir():
                    shutil.copytree(str(path), str(dest), dirs_exist_ok=True)
                else:
                    shutil.copy2(str(path), str(dest))
            else:
                path.rename(dest)
            return f"{action} concluido: {path} -> {dest}"

        if action == "delete":
            if not path.exists():
                return f"Nao existe: {path}"
            if path.is_dir():
                shutil.rmtree(str(path))
            else:
                path.unlink()
            return f"Apagado: {path}"

        return f"Acao desconhecida: {action}"
    except ValueError as exc:
        return f"Negado: {exc}"
    except Exception as exc:
        return f"Falha em {action}: {exc}"
