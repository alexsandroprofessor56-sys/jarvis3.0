import json
from datetime import datetime
from pathlib import Path

import config

MAX_ITEMS = 500

def _file() -> Path:
    base = Path(getattr(config, "BASE_DIR", Path.home() / "jarvis"))
    return base / "reminders.json"

def _load() -> list[dict]:
    p = _file()
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []

def _save(items: list[dict]) -> None:
    p = _file()
    p.parent.mkdir(parents=True, exist_ok=True)
    if len(items) > MAX_ITEMS:
        items = items[-MAX_ITEMS:]
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        p.chmod(0o600)
    except OSError:
        pass

def add(text: str, when: str = "") -> str:
    text = " ".join(str(text).split()).strip()
    when = " ".join(str(when).split()).strip()
    if not text:
        return "Informe o lembrete."
    items = _load()
    item = {
        "id": (max([int(x.get("id", 0)) for x in items] or [0]) + 1),
        "text": text,
        "when": when,
        "done": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    items.append(item)
    _save(items)
    if when:
        return f"Lembrete salvo: {text} (quando: {when})."
    return f"Lembrete salvo: {text}."

def list_items(include_done: bool = False, limit: int = 30) -> str:
    items = _load()
    if not include_done:
        items = [x for x in items if not x.get("done")]
    if not items:
        return "Nenhum lembrete pendente." if not include_done else "Nenhum lembrete."
    lines = []
    for x in items[-limit:]:
        status = "ok" if x.get("done") else "pendente"
        when = f" | quando: {x.get('when')}" if x.get("when") else ""
        lines.append(f"{x.get('id')}. [{status}] {x.get('text','')}{when}")
    return "Lembretes:\\n" + "\n".join(lines)

def done(item_id) -> str:
    try:
        item_id = int(item_id)
    except Exception:
        return "Informe o ID numerico do lembrete."
    items = _load()
    for x in items:
        if int(x.get("id", -1)) == item_id:
            x["done"] = True
            x["done_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _save(items)
            return f"Lembrete {item_id} marcado como concluido."
    return f"Lembrete {item_id} nao encontrado."

def remove(item_id) -> str:
    try:
        item_id = int(item_id)
    except Exception:
        return "Informe o ID numerico do lembrete."
    items = _load()
    new_items = [x for x in items if int(x.get("id", -1)) != item_id]
    if len(new_items) == len(items):
        return f"Lembrete {item_id} nao encontrado."
    _save(new_items)
    return f"Lembrete {item_id} removido."

def clear_done() -> str:
    items = _load()
    new_items = [x for x in items if not x.get("done")]
    removed = len(items) - len(new_items)
    _save(new_items)
    return f"Removidos {removed} lembretes concluidos."

def add_task(task: str, when: str = "") -> str:
    """Alias para add (mantido por compatibilidade)"""
    return add(task, when)

def list_tasks(include_done: bool = False, limit: int = 30) -> str:
    """Alias para list_items (mantido por compatibilidade)"""
    return list_items(include_done, limit)

def done_task(item_id) -> str:
    """Alias para done (mantido por compatibilidade)"""
    return done(item_id)

def remove_task(item_id) -> str:
    """Alias para remove (mantido por compatibilidade)"""
    return remove(item_id)

def clear_done_tasks() -> str:
    """Alias para clear_done (mantido por compatibilidade)"""
    return clear_done()