from jarvis import memory

NAME = "memory_store"

SCHEMA = {
    "name": NAME,
    "description": (
        "Memoria persistente do Jarvis. Use para salvar/lembrar informacoes do usuario "
        "que devem continuar valendo em outras sessoes (preferencias, fatos, projetos, nomes, horarios). "
        "Acoes: save (salva fato/preferencia), note (salva nota), list (mostra memoria), forget (remove item por texto), clear (limpa tudo)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "save | note | list | forget | clear"},
            "text": {"type": "string", "description": "Conteudo para salvar/buscar/remover."},
            "limit": {"type": "integer", "description": "Limite para list (padrao 20)."},
        },
        "required": ["action"],
    },
}


def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()
    text = str(args.get("text", "")).strip()
    limit = args.get("limit", 20)
    try:
        limit = max(1, min(100, int(limit)))
    except Exception:
        limit = 20

    if action == "save":
        return memory.add_fact(text)
    if action == "note":
        return memory.add_note(text)
    if action == "list":
        return memory.list_memory(limit=limit)
    if action == "forget":
        return memory.forget(text)
    if action == "clear":
        return memory.clear_memory()
    return "Acao desconhecida. Use save, note, list, forget ou clear."
