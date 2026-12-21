import ctypes
import os

NAME = "window_control"

SCHEMA = {
    "name": NAME,
    "description": (
        "Controle de janelas do Windows (listar, focar, minimizar, maximizar, restaurar, fechar). "
        "Use title com parte do titulo da janela."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "list | focus | minimize | maximize | restore | close"},
            "title": {"type": "string", "description": "Parte do titulo da janela (obrigatorio exceto list)."},
            "limit": {"type": "integer", "description": "Limite de janelas para list (padrao 30)."},
        },
        "required": ["action"],
    },
}

SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
WM_CLOSE = 0x0010


def _iter_windows():
    if os.name != "nt":
        return []
    user32 = ctypes.windll.user32
    titles = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_proc(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = (buf.value or "").strip()
        if title:
            titles.append((hwnd, title))
        return True

    user32.EnumWindows(enum_proc, 0)
    return titles


def _find_hwnd(title_query: str):
    q = (title_query or "").strip().lower()
    if not q:
        return None, []
    windows = _iter_windows()
    exact = [(hwnd, t) for hwnd, t in windows if t.lower() == q]
    if exact:
        return exact[0][0], [t for _, t in exact]
    partial = [(hwnd, t) for hwnd, t in windows if q in t.lower()]
    if partial:
        return partial[0][0], [t for _, t in partial]
    return None, []


def run(args: dict) -> str:
    if os.name != "nt":
        return "Erro: Ferramenta de controle de janelas apenas para Windows."

    action = str(args.get("action", "")).strip().lower()
    title = str(args.get("title", "")).strip()
    try:
        limit = max(1, min(100, int(args.get("limit", 30))))
    except Exception:
        limit = 30

    if action == "list":
        windows = _iter_windows()[:limit]
        if not windows:
            return "Nenhuma janela visivel encontrada."
        return "Janelas visiveis:\n" + "\n".join(f"- {t}" for _, t in windows)

    hwnd, matches = _find_hwnd(title)
    if not hwnd:
        return f"Janela com titulo contendo '{title}' nao encontrada."

    user32 = ctypes.windll.user32
    try:
        if action == "focus":
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            return f"Janela em foco: {matches[0]}"
        if action == "close":
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            return f"Comando para fechar enviado: {matches[0]}"
        if action == "minimize":
            user32.ShowWindow(hwnd, SW_MINIMIZE)
            return f"Janela minimizada: {matches[0]}"
        if action == "maximize":
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            return f"Janela maximizada: {matches[0]}"
        if action == "restore":
            user32.ShowWindow(hwnd, SW_RESTORE)
            return f"Janela restaurada: {matches[0]}"
        return f"Acao desconhecida: {action}"
    except Exception as e:
        return f"Erro ao manipular janela: {e}"
