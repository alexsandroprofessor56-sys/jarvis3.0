from jarvis.reminders import add, list_items, done, remove, clear_done

NAME = "reminders"

SCHEMA = {
    "name": NAME,
    "description": (
        "Gerencia lembretes/tarefas locais do usuario (persistente). "
        "Acoes: add (criar), list (listar), done (marcar concluido), remove (remover), clear_done (limpar concluidos)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "add | list | done | remove | clear_done"},
            "text": {"type": "string", "description": "Texto do lembrete (para add)."},
            "when": {"type": "string", "description": "Quando/horario/data opcional (para add)."},
            "id": {"type": "integer", "description": "ID do lembrete (para done/remove)."},
            "include_done": {"type": "boolean", "description": "Incluir concluidos no list."},
        },
        "required": ["action"],
    },
}

def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()
    if action == "add":
        return reminders.add(str(args.get("text", "")), str(args.get("when", "")))
    if action == "list":
        return reminders.list_items(bool(args.get("include_done", False)))
    if action == "done":
        return reminders.done(args.get("id"))
    if action == "remove":
        return reminders.remove(args.get("id"))
    if action == "clear_done":
        return reminders.clear_done()
    return "Acao desconhecida. Use add, list, done, remove ou clear_done."