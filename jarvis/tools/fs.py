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
        "find (buscar por nome), search_content (buscar texto dentro de arquivos), "
        "disk_usage (espaco em disco)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "list | read | write | create_dir | move | copy | rename | delete | find | search_content | disk_usage",
            },
            "path": {"type": "string", "description": "Caminho do arquivo ou pasta (aceita ~)."},
            "dest": {"type": "string", "description": "Destino, para move/copy/rename."},
            "content": {"type": "string", "description": "Conteudo, para write."},
            "pattern": {"type": "string", "description": "Padrao de nome para find/search_content (ex.: *.pdf, *.txt)."},
            "query": {"type": "string", "description": "Texto a procurar dentro dos arquivos (para search_content)."},
            "max_results": {"type": "integer", "description": "Maximo de resultados (padrao 50)."},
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


def _iter_files(base: Path, pattern: str):
    if base.is_file():
        yield base
        return
    for p in base.rglob(pattern):
        if p.is_file():
            yield p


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
            max_results = max(1, min(200, int(args.get("max_results", 50) or 50)))
            matches = []
            try:
                for p in base.rglob(pattern):
                    try:
                        matches.append(str(p.relative_to(config.HOME)))
                    except (ValueError, OSError):
                        matches.append(str(p))
                    if len(matches) >= max_results:
                        break
            except (PermissionError, OSError):
                pass
            return "Encontrados: " + ", ".join(matches) if matches else "Nenhum arquivo encontrado."

        if action in {"search_content", "grep", "search"}:
            base = _resolve(str(args.get("path", "~")))
            pattern = str(args.get("pattern", "*")).strip() or "*"
            query = str(args.get("query", "")).strip()
            if not query:
                return "Informe o texto a procurar (query)."
            max_results = max(1, min(200, int(args.get("max_results", 50) or 50)))
            q = query.lower()
            results = []
            scanned = 0
            for p in _iter_files(base, pattern):
                scanned += 1
                if scanned > 2000:
                    break
                try:
                    # pula arquivos grandes/binarios provaveis
                    if p.stat().st_size > 2_000_000:
                        continue
                    text = p.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                for i, line in enumerate(text.splitlines(), start=1):
                    if q in line.lower():
                        snippet = " ".join(line.strip().split())[:180]
                        try:
                            rel = str(p.relative_to(config.HOME))
                        except Exception:
                            rel = str(p)
                        results.append(f"{rel}:{i}: {snippet}")
                        if len(results) >= max_results:
                            return "Ocorrencias:\n" + "\n".join(results)
            return "Ocorrencias:\n" + "\n".join(results) if results else "Nenhuma ocorrencia encontrada."

        path = _resolve(str(args.get("path", "")))

        if action == "list":
            if not path.exists():
                return f"Nao existe: {path}"
            if path.is_file():
                return f"{path.name} ({path.stat().st_size} bytes)"
            items = []
            for p in sorted(path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                suffix = "/" if p.is_dir() else ""
                items.append(p.name + suffix)
                if len(items) >= 200:
                    items.append("... (mais itens)")
                    break
            return "Conteudo de " + str(path) + ":\n" + "\n".join(items)

        if action == "read":
            if not path.is_file():
                return f"Arquivo nao encontrado: {path}"
            max_chars = max(200, min(20000, int(args.get("max_results", MAX_READ) or MAX_READ)))
            text = path.read_text(encoding="utf-8", errors="replace")
            if len(text) > max_chars:
                return text[:max_chars] + f"\n\n[... truncado em {max_chars} caracteres ...]"
            return text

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
