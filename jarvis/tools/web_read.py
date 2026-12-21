import re
import ssl
import urllib.request
from html.parser import HTMLParser
from jarvis.web_utils import clean_page_text, summarize_text

NAME = "read_web_page"

SCHEMA = {
    "name": NAME,
    "description": (
        "Le o conteudo de uma pagina web e retorna o texto principal. "
        "Use para pesquisar/consultar informacoes quando o usuario pedir para buscar algo na internet "
        "e voce precisar do conteudo da pagina (nao apenas abrir no navegador)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL completa (https://...)."},
            "max_chars": {"type": "integer", "description": "Limite de caracteres retornados (padrao 4000)."},
        },
        "required": ["url"],
    },
}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._parts = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg", "header", "footer", "nav"):
            self._skip += 1
        if tag in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"):
            self._parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "header", "footer", "nav") and self._skip:
            self._skip -= 1
        if tag in ("p", "div", "li", "tr", "section", "article"):
            self._parts.append("\n")

    def handle_data(self, data):
        if self._skip:
            return
        text = data.strip()
        if text:
            self._parts.append(text + " ")


def run(args: dict) -> str:
    url = str(args.get("url", "")).strip()
    if not url:
        return "Informe a URL."
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        max_chars = int(args.get("max_chars", 4000))
    except Exception:
        max_chars = 4000
    max_chars = max(500, min(12000, max_chars))

    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Jarvis/1.0"},
        )
        context = None
        try:
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            context = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=15, context=context) as resp:
            raw = resp.read(2_000_000)
            ctype = (resp.headers.get("Content-Type") or "").lower()
    except Exception as exc:
        return f"Falha ao abrir a pagina: {exc}"

    # guess encoding
    charset = "utf-8"
    m = re.search(r"charset=([^\s;]+)", ctype)
    if m:
        charset = m.group(1).strip('\"\'') or "utf-8"
    try:
        html = raw.decode(charset, errors="replace")
    except Exception:
        html = raw.decode("utf-8", errors="replace")

    parser = _TextExtractor()
    try:
        parser.feed(html)
    except Exception:
        pass
    text = "".join(parser._parts)
    text = clean_page_text(text)
    if not text:
        return "Nao consegui extrair texto util dessa pagina."
    note = ""
    low = html.lower()
    if len(text) < 400 and ("enable javascript" in low or "captcha" in low or "cloudflare" in low or "robot check" in low):
        note = "\n[Aviso: pagina pode exigir JavaScript/login/captcha; o leitor simples pode nao ver tudo.]"
    if len(text) > max_chars:
        text = text[:max_chars] + "\n[...] (texto cortado)"
    return f"Conteudo de {url}:\n{text}{note}"
