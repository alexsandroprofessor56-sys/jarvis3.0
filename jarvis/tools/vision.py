"""Ferramenta de visao computacional e navegacao autonoma.

Acoes principais:
- screen_capture: captura a tela
- screen_analyze: captura + OCR + deteccao de elementos
- ocr: extrai texto de imagem
- web_open: abre URL em navegador automatizado (Playwright)
- web_click/type/press/scroll/extract/screenshot/back/forward: interacao DOM
- web_tabs: lista abas
- web_close: fecha aba
- agent_run: executa objetivo autonomo com autocorrecao e memoria

Observacao: dependencias opcionais (playwright/opencv/pytesseract/mss/fastapi).
Se faltar algo, retorna mensagem clara sem quebrar o Jarvis.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

NAME = "vision_control"

SCHEMA = {
    "name": NAME,
    "description": (
        "Visao computacional e navegacao autonoma. "
        "Use para capturar/analisar a tela, ler texto (OCR), identificar elementos, "
        "controlar navegador via DOM (abrir, clicar, digitar, extrair), "
        "gerenciar multiplas abas e executar objetivos autonomos com memoria/autocorrecao. "
        "Acoes: screen_capture, screen_analyze, ocr, web_open, web_click, web_type, "
        "web_press, web_scroll, web_extract, web_screenshot, web_tabs, web_close, "
        "web_back, web_forward, agent_run, memory_recall, memory_runs."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": (
                    "screen_capture | screen_analyze | ocr | web_open | web_click | web_type | "
                    "web_press | web_scroll | web_extract | web_screenshot | web_tabs | web_close | "
                    "web_back | web_forward | agent_run | memory_recall | memory_runs"
                ),
            },
            "target": {"type": "string", "description": "URL, seletor CSS, texto alvo, caminho de imagem, etc."},
            "value": {"type": "string", "description": "Texto para digitar, tecla, query, etc."},
            "tab": {"type": "string", "description": "Nome da aba (default: main)."},
            "goal": {"type": "string", "description": "Objetivo para agent_run."},
            "monitor": {"type": "integer", "description": "Monitor para captura (default 1)."},
            "lang": {"type": "string", "description": "Idioma OCR (default por+eng)."},
            "max_steps": {"type": "integer", "description": "Limite de passos do agente (default 8)."},
            "timeout_ms": {"type": "integer", "description": "Timeout em ms para acoes web."},
        },
        "required": ["action"],
    },
}


# --- helpers ---

_ASYNC_LOOP = None
_ASYNC_THREAD = None
_ASYNC_LOCK = __import__("threading").Lock()


def _get_async_loop():
    """Loop persistente em thread dedicada.

    Necessario porque Playwright async amarra objetos ao event loop.
    Cada chamada de ferramenta do Jarvis e sincrona e independente;
    usar asyncio.run() por chamada fechava o loop e quebrava o navegador.
    """
    global _ASYNC_LOOP, _ASYNC_THREAD
    with _ASYNC_LOCK:
        if _ASYNC_LOOP is not None and _ASYNC_LOOP.is_running():
            return _ASYNC_LOOP
        loop = asyncio.new_event_loop()

        def _runner():
            asyncio.set_event_loop(loop)
            loop.run_forever()

        t = __import__("threading").Thread(target=_runner, daemon=True, name="jarvis-vision-loop")
        t.start()
        _ASYNC_LOOP = loop
        _ASYNC_THREAD = t
        return _ASYNC_LOOP


def _run_async(coro, timeout: float = 120.0):
    loop = _get_async_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result(timeout=timeout)


def _get_navigator():
    # singleton por processo para manter abas vivas entre comandos
    from jarvis.tools import _ctx

    nav = _ctx.state.get("vision_navigator")
    if nav is None:
        from jarvis.vision.navigator import Navigator

        nav = Navigator(headless=False)
        _ctx.state["vision_navigator"] = nav
    return nav


def _get_memory():
    from jarvis.tools import _ctx

    mem = _ctx.state.get("vision_memory")
    if mem is None:
        from jarvis.vision.memory import OperationalMemory

        mem = OperationalMemory()
        _ctx.state["vision_memory"] = mem
    return mem


def _ok(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


# --- actions ---

def _screen_capture(args: dict) -> str:
    from jarvis.vision.screen import capture_screen

    monitor = int(args.get("monitor") or 1)
    target = str(args.get("target") or "").strip() or None
    res = capture_screen(path=target, monitor=monitor)
    return _ok({"ok": True, "action": "screen_capture", "result": res.model_dump()})


def _screen_analyze(args: dict) -> str:
    from jarvis.vision.analyzer import analyze_screen

    monitor = int(args.get("monitor") or 1)
    lang = str(args.get("lang") or "por+eng")
    res = analyze_screen(monitor=monitor, lang=lang, include_ocr=True)
    # resumir para nao estourar contexto
    elements = [e.model_dump() for e in res.elements[:60]]
    payload = {
        "ok": True,
        "action": "screen_analyze",
        "capture": res.capture.model_dump(),
        "summary": res.summary,
        "text": (res.ocr.text[:2000] if res.ocr and res.ocr.text else ""),
        "elements": elements,
    }
    return _ok(payload)


def _ocr(args: dict) -> str:
    from jarvis.vision.ocr import extract_text, tesseract_available

    target = str(args.get("target") or "").strip()
    if not target:
        return _ok({"ok": False, "error": "Informe target com o caminho da imagem."})
    if not tesseract_available():
        return _ok({
            "ok": False,
            "error": "tesseract nao encontrado no sistema. Instale o pacote tesseract-ocr.",
        })
    lang = str(args.get("lang") or "por+eng")
    res = extract_text(target, lang=lang)
    return _ok({"ok": True, "action": "ocr", "text": res.text[:4000], "spans": [s.model_dump() for s in res.spans[:120]]})


def _web_action(args: dict) -> str:
    action = str(args.get("action") or "")
    nav = _get_navigator()
    cmd = {
        "action": {
            "web_open": "open",
            "web_click": "click",
            "web_type": "type",
            "web_press": "press",
            "web_scroll": "scroll",
            "web_extract": "extract",
            "web_screenshot": "screenshot",
            "web_tabs": "list_tabs",
            "web_close": "close",
            "web_back": "back",
            "web_forward": "forward",
        }.get(action, action),
        "target": args.get("target", ""),
        "value": args.get("value", ""),
        "tab": args.get("tab") or "main",
        "timeout_ms": int(args.get("timeout_ms") or 10000),
    }
    # heuristica: Enter automatico quando digita em busca
    if cmd["action"] == "type" and isinstance(cmd.get("target"), str):
        t = cmd["target"].lower()
        if "search" in t or "q" == t or "pesquis" in t:
            cmd["press_enter"] = True
    res = _run_async(nav.execute(cmd))
    data = res.model_dump()
    # limitar payload grande
    if isinstance(data.get("data"), dict) and "html" in data["data"]:
        data["data"]["html"] = data["data"]["html"][:5000]
    return _ok(data)


def _agent_run(args: dict) -> str:
    from jarvis.vision.agent import VisionAgent

    goal = str(args.get("goal") or args.get("target") or "").strip()
    if not goal:
        return _ok({"ok": False, "error": "Informe goal (objetivo) para agent_run."})
    max_steps = int(args.get("max_steps") or 8)
    tab = str(args.get("tab") or "main")
    nav = _get_navigator()
    mem = _get_memory()
    agent = VisionAgent(navigator=nav, memory=mem)
    plan = _run_async(agent.run_goal(goal=goal, max_steps=max_steps, tab=tab))
    return _ok({"ok": True, "action": "agent_run", "plan": plan.model_dump()})


def _memory_recall(args: dict) -> str:
    mem = _get_memory()
    query = str(args.get("value") or args.get("target") or "")
    kind = args.get("kind")
    items = mem.recall(query=query, kind=kind, limit=20)
    return _ok({"ok": True, "action": "memory_recall", "items": items})


def _memory_runs(args: dict) -> str:
    mem = _get_memory()
    runs = mem.list_runs(limit=10)
    return _ok({"ok": True, "action": "memory_runs", "runs": runs})


def run(args: dict) -> str:
    action = str(args.get("action") or "").strip().lower()
    try:
        if action == "screen_capture":
            return _screen_capture(args)
        if action == "screen_analyze":
            return _screen_analyze(args)
        if action == "ocr":
            return _ocr(args)
        if action in {
            "web_open", "web_click", "web_type", "web_press", "web_scroll",
            "web_extract", "web_screenshot", "web_tabs", "web_close",
            "web_back", "web_forward",
        }:
            return _web_action(args)
        if action == "agent_run":
            return _agent_run(args)
        if action == "memory_recall":
            return _memory_recall(args)
        if action == "memory_runs":
            return _memory_runs(args)
        return _ok({
            "ok": False,
            "error": f"Acao desconhecida: {action}",
            "hint": "Use screen_capture, screen_analyze, ocr, web_open, web_click, web_type, web_extract, web_tabs, agent_run, memory_recall.",
        })
    except Exception as exc:
        return _ok({"ok": False, "action": action, "error": f"{type(exc).__name__}: {exc}"})
