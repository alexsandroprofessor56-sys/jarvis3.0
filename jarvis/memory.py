import json
from pathlib import Path

import config

MAX_ITEMS = 200


def _memory_file() -> Path:
    base = Path(getattr(config, "BASE_DIR", Path.home() / "jarvis"))
    return base / "memory.json"


def _load() -> dict:
    path = _memory_file()
    if not path.exists():
        return {"facts": [], "notes": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"facts": [], "notes": []}
        data.setdefault("facts", [])
        data.setdefault("notes", [])
        if not isinstance(data["facts"], list):
            data["facts"] = []
        if not isinstance(data["notes"], list):
            data["notes"] = []
        return data
    except Exception:
        return {"facts": [], "notes": []}


def _save(data: dict) -> None:
    path = _memory_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    # trim
    for k in ("facts", "notes"):
        items = data.get(k, [])
        if isinstance(items, list) and len(items) > MAX_ITEMS:
            data[k] = items[-MAX_ITEMS:]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def add_fact(text: str) -> str:
    text = " ".join(str(text).split()).strip()
    if not text:
        return "Nada para salvar."
    data = _load()
    facts = data.setdefault("facts", [])
    if text.lower() in (str(x).lower() for x in facts):
        return "Isso ja estava salvo na memoria."
    facts.append(text)
    _save(data)
    return f"Salvo na memoria: {text}"


def add_note(text: str) -> str:
    text = " ".join(str(text).split()).strip()
    if not text:
        return "Nada para salvar."
    data = _load()
    notes = data.setdefault("notes", [])
    notes.append(text)
    _save(data)
    return "Nota salva na memoria."


def list_memory(limit: int = 20) -> str:
    data = _load()
    facts = [str(x) for x in data.get("facts", []) if str(x).strip()]
    notes = [str(x) for x in data.get("notes", []) if str(x).strip()]
    if not facts and not notes:
        return "Memoria vazia."
    lines = []
    if facts:
        lines.append("Fatos/preferencias:")
        for i, f in enumerate(facts[-limit:], 1):
            lines.append(f"{i}. {f}")
    if notes:
        lines.append("Notas recentes:")
        for i, n in enumerate(notes[-limit:], 1):
            lines.append(f"{i}. {n}")
    return "\n".join(lines)


def forget(text: str) -> str:
    text = " ".join(str(text).split()).strip().lower()
    if not text:
        return "Diga o que devo esquecer."
    data = _load()
    removed = 0
    for key in ("facts", "notes"):
        items = data.get(key, [])
        keep = []
        for x in items:
            sx = str(x)
            if text in sx.lower():
                removed += 1
            else:
                keep.append(sx)
        data[key] = keep
    _save(data)
    if removed:
        return f"Removi {removed} item(ns) da memoria."
    return "Nao encontrei isso na memoria."


def clear_memory() -> str:
    _save({"facts": [], "notes": []})
    return "Memoria limpa."


def context_block(limit: int = 30) -> str:
    data = _load()
    facts = [str(x) for x in data.get("facts", []) if str(x).strip()][-limit:]
    notes = [str(x) for x in data.get("notes", []) if str(x).strip()][-10:]
    if not facts and not notes:
        return ""
    parts = []
    if facts:
        parts.append("Fatos/preferencias do usuario: " + " | ".join(facts))
    if notes:
        parts.append("Notas recentes: " + " | ".join(notes))
    return "\n".join(parts)
