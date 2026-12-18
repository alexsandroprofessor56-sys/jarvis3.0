import urllib.parse
import webbrowser

NAME = "control_browser"

SCHEMA = {
    "name": NAME,
    "description": (
        "Controla o navegador. Acoes: open (abrir uma URL), "
        "search (pesquisar na web no Google), youtube (procurar ou tocar video no YouTube), "
        "news (abrir noticias sobre um tema)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "open | search | youtube | news"},
            "query": {"type": "string", "description": "Termo de busca ou URL, conforme a acao."},
        },
        "required": ["action"],
    },
}


def _open(url: str) -> str:
    try:
        opened = webbrowser.open(url)
        if opened is False:
            return f"Nao consegui abrir o navegador para: {url}"
        return f"Abrindo no navegador: {url}"
    except Exception as exc:
        return f"Nao consegui abrir o navegador: {exc}"


def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()
    query = str(args.get("query", "")).strip()

    if action == "open":
        url = query if query.startswith(("http://", "https://")) else f"https://{query}"
        return _open(url)

    if action == "search":
        q = urllib.parse.quote_plus(query)
        return _open(f"https://www.google.com/search?q={q}")

    if action == "youtube":
        q = urllib.parse.quote_plus(query)
        return _open(f"https://www.youtube.com/results?search_query={q}")

    if action == "news":
        q = urllib.parse.quote_plus(query)
        return _open(f"https://news.google.com/search?q={q}")

    return f"Acao desconhecida: {action}"
