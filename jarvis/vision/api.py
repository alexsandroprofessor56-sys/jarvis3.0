"""FastAPI + WebSocket para o modulo de visao/navegacao.

Permite controlar o navegador/visao em tempo real a partir do Jarvis ou externo.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from .agent import VisionAgent
from .analyzer import analyze_screen
from .memory import OperationalMemory
from .navigator import Navigator
from .ocr import extract_text
from .screen import capture_screen


def create_app(headless: bool = False) -> FastAPI:
    app = FastAPI(title="Jarvis Vision API", version="0.1.0")
    nav = Navigator(headless=headless)
    memory = OperationalMemory()
    agent = VisionAgent(navigator=nav, memory=memory, headless=headless)
    clients: set[WebSocket] = set()

    async def broadcast(event: dict[str, Any]):
        dead = []
        msg = json.dumps(event, ensure_ascii=False)
        for ws in list(clients):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            clients.discard(ws)

    @app.on_event("startup")
    async def _startup():
        # Nao inicia browser automaticamente (custo). Inicia sob demanda.
        pass

    @app.on_event("shutdown")
    async def _shutdown():
        await nav.close()

    @app.get("/health")
    async def health():
        return {"ok": True, "service": "jarvis-vision"}

    @app.get("/screen/capture")
    async def screen_capture(monitor: int = 1):
        res = capture_screen(monitor=monitor)
        return JSONResponse(res.model_dump())

    @app.get("/screen/analyze")
    async def screen_analyze(monitor: int = 1, lang: str = "por+eng"):
        res = analyze_screen(monitor=monitor, lang=lang)
        return JSONResponse(res.model_dump())

    @app.post("/ocr")
    async def ocr_endpoint(payload: dict[str, Any]):
        path = payload.get("path")
        lang = payload.get("lang", "por+eng")
        if not path:
            return JSONResponse({"ok": False, "error": "path obrigatorio"}, status_code=400)
        res = extract_text(path, lang=lang)
        return JSONResponse(res.model_dump())

    @app.get("/tabs")
    async def tabs():
        return {"ok": True, "tabs": await nav.list_tabs()}

    @app.post("/navigate")
    async def navigate(payload: dict[str, Any]):
        await broadcast({"type": "command", "payload": payload})
        res = await nav.execute(payload)
        await broadcast({"type": "result", "payload": res.model_dump()})
        return JSONResponse(res.model_dump())

    @app.post("/agent/run")
    async def agent_run(payload: dict[str, Any]):
        goal = (payload.get("goal") or "").strip()
        max_steps = int(payload.get("max_steps") or 8)
        tab = payload.get("tab") or "main"
        if not goal:
            return JSONResponse({"ok": False, "error": "goal obrigatorio"}, status_code=400)
        await broadcast({"type": "agent_start", "goal": goal})
        plan = await agent.run_goal(goal=goal, max_steps=max_steps, tab=tab)
        await broadcast({"type": "agent_done", "plan": plan.model_dump()})
        return JSONResponse(plan.model_dump())

    @app.get("/memory")
    async def memory_list(query: str = "", kind: Optional[str] = None, limit: int = 20):
        return {"ok": True, "items": memory.recall(query=query, kind=kind, limit=limit)}

    @app.get("/runs")
    async def runs(limit: int = 10):
        return {"ok": True, "runs": memory.list_runs(limit=limit)}

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws.accept()
        clients.add(ws)
        await ws.send_text(json.dumps({"type": "hello", "message": "jarvis-vision conectado"}))
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    msg = json.loads(raw)
                except Exception:
                    msg = {"action": "extract", "target": "body"}
                if msg.get("type") == "agent":
                    goal = msg.get("goal", "")
                    plan = await agent.run_goal(goal=goal, max_steps=int(msg.get("max_steps") or 8), tab=msg.get("tab") or "main")
                    await ws.send_text(json.dumps({"type": "agent_done", "plan": plan.model_dump()}, ensure_ascii=False))
                else:
                    res = await nav.execute(msg)
                    await ws.send_text(json.dumps({"type": "result", "payload": res.model_dump()}, ensure_ascii=False))
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(ws)

    return app


app = create_app(headless=False)


def run(host: str = "127.0.0.1", port: int = 8765, headless: bool = False):
    import uvicorn

    uvicorn.run(create_app(headless=headless), host=host, port=port)


if __name__ == "__main__":
    run()
