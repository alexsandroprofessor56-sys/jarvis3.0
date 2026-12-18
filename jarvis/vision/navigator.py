"""Multinavegacao com Playwright (async) - controla varias abas/tarefas.

Este modulo e o nucleo para "multinavegacao": varias abas nomeadas, cada uma
com estado. Tambem expoe operacoes de alto nivel para o agente.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from .models import NavigateResult


class Navigator:
    def __init__(self, headless: bool = False):
        self.headless = headless
        self._pw = None
        self._browser = None
        self._context = None
        self._pages: dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self._default_tab = "main"

    async def start(self):
        async with self._lock:
            if self._pw is not None and self._browser is not None:
                try:
                    if self._browser.is_connected():
                        return
                except Exception:
                    pass
                # browser morto: resetar estado
                await self._reset_locked()
            try:
                from playwright.async_api import async_playwright
            except Exception as exc:
                raise RuntimeError(
                    "playwright nao esta instalado. Instale com: pip install playwright && playwright install"
                ) from exc
            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.launch(headless=self.headless)
            self._context = await self._browser.new_context(viewport={"width": 1366, "height": 768})
            self._pages[self._default_tab] = await self._context.new_page()

    async def _reset_locked(self):
        for name, page in list(self._pages.items()):
            try:
                await page.close()
            except Exception:
                pass
        self._pages.clear()
        try:
            if self._context:
                await self._context.close()
        except Exception:
            pass
        try:
            if self._browser:
                await self._browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                await self._pw.stop()
        except Exception:
            pass
        self._pw = self._browser = self._context = None

    async def ensure_started(self):
        if self._pw is None or self._browser is None:
            await self.start()
            return
        try:
            if not self._browser.is_connected():
                await self.start()
        except Exception:
            await self.start()

    async def _page(self, tab: Optional[str] = None):
        await self.ensure_started()
        name = tab or self._default_tab
        page = self._pages.get(name)
        if page is None:
            page = await self._context.new_page()
            self._pages[name] = page
            return name, page
        # auto-recuperacao se pagina fechada
        try:
            if page.is_closed():
                page = await self._context.new_page()
                self._pages[name] = page
        except Exception:
            page = await self._context.new_page()
            self._pages[name] = page
        return name, page

    async def list_tabs(self) -> list[dict[str, str]]:
        await self.ensure_started()
        out = []
        for name, page in self._pages.items():
            try:
                out.append({"tab": name, "url": page.url, "title": await page.title()})
            except Exception:
                out.append({"tab": name, "url": "", "title": ""})
        return out

    async def open(self, url: str, tab: Optional[str] = None, timeout_ms: int = 15000) -> NavigateResult:
        name, page = await self._page(tab)
        url = (url or "").strip()
        if url.startswith(("data:", "file:", "about:", "chrome:", "blob:")):
            pass
        elif not url.startswith(("http://", "https://")):
            url = "https://" + url
        await page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
        return NavigateResult(ok=True, action="open", message="Pagina aberta", url=page.url, title=await page.title(), tab=name)

    async def goto(self, url: str, tab: Optional[str] = None, timeout_ms: int = 15000) -> NavigateResult:
        return await self.open(url, tab=tab, timeout_ms=timeout_ms)

    async def click(self, target: str, tab: Optional[str] = None, timeout_ms: int = 8000) -> NavigateResult:
        name, page = await self._page(tab)
        # tenta seletor, depois texto, depois role/button name
        try:
            await page.locator(target).first.click(timeout=timeout_ms)
            return NavigateResult(ok=True, action="click", message=f"Cliquei em {target}", url=page.url, title=await page.title(), tab=name)
        except Exception:
            pass
        try:
            await page.get_by_text(target, exact=False).first.click(timeout=timeout_ms)
            return NavigateResult(ok=True, action="click", message=f"Cliquei no texto {target}", url=page.url, title=await page.title(), tab=name)
        except Exception:
            pass
        try:
            await page.get_by_role("button", name=target).first.click(timeout=timeout_ms)
            return NavigateResult(ok=True, action="click", message=f"Cliquei no botao {target}", url=page.url, title=await page.title(), tab=name)
        except Exception as exc:
            return NavigateResult(ok=False, action="click", message=f"Falha ao clicar em {target}: {exc}", url=page.url, title=await page.title(), tab=name)

    async def type_text(self, target: str, value: str, tab: Optional[str] = None, timeout_ms: int = 8000, press_enter: bool = False) -> NavigateResult:
        name, page = await self._page(tab)
        try:
            loc = page.locator(target).first
            await loc.fill(value, timeout=timeout_ms)
            if press_enter:
                await loc.press("Enter")
            return NavigateResult(ok=True, action="type", message=f"Preenchi {target}", url=page.url, title=await page.title(), tab=name)
        except Exception:
            # fallback: foco no body e digita (ou input por placeholder)
            try:
                await page.get_by_placeholder(target, exact=False).first.fill(value, timeout=timeout_ms)
                if press_enter:
                    await page.keyboard.press("Enter")
                return NavigateResult(ok=True, action="type", message=f"Preenchi campo {target}", url=page.url, title=await page.title(), tab=name)
            except Exception as exc:
                return NavigateResult(ok=False, action="type", message=f"Falha ao digitar em {target}: {exc}", url=page.url, title=await page.title(), tab=name)

    async def press(self, key: str, tab: Optional[str] = None) -> NavigateResult:
        name, page = await self._page(tab)
        await page.keyboard.press(key)
        return NavigateResult(ok=True, action="press", message=f"Tecla {key}", url=page.url, title=await page.title(), tab=name)

    async def scroll(self, dy: int = 800, tab: Optional[str] = None) -> NavigateResult:
        name, page = await self._page(tab)
        await page.mouse.wheel(0, dy)
        return NavigateResult(ok=True, action="scroll", message=f"Scroll {dy}", url=page.url, title=await page.title(), tab=name)

    async def wait(self, ms: int = 1000, tab: Optional[str] = None) -> NavigateResult:
        name, page = await self._page(tab)
        await page.wait_for_timeout(ms)
        return NavigateResult(ok=True, action="wait", message=f"Aguardei {ms}ms", url=page.url, title=await page.title(), tab=name)

    async def screenshot(self, tab: Optional[str] = None, path: Optional[str] = None, full_page: bool = False) -> NavigateResult:
        name, page = await self._page(tab)
        if not path:
            from pathlib import Path
            base = Path.home() / ".local" / "share" / "jarvis" / "captures"
            base.mkdir(parents=True, exist_ok=True)
            path = str(base / f"tab_{name}_{int(time.time()*1000)}.png")
        await page.screenshot(path=path, full_page=full_page)
        return NavigateResult(ok=True, action="screenshot", message="Screenshot salvo", url=page.url, title=await page.title(), tab=name, screenshot=path)

    async def extract(self, selector: str = "body", tab: Optional[str] = None, max_chars: int = 5000) -> NavigateResult:
        name, page = await self._page(tab)
        try:
            text = await page.inner_text(selector)
        except Exception as exc:
            return NavigateResult(ok=False, action="extract", message=f"Falha ao extrair: {exc}", url=page.url, title=await page.title(), tab=name)
        text = " ".join((text or "").split())
        total = len(text)
        text = text[:max_chars]
        return NavigateResult(ok=True, action="extract", message="Texto extraido", url=page.url, title=await page.title(), tab=name, data={"text": text, "truncated": total > max_chars, "total_chars": total})

    async def content(self, tab: Optional[str] = None) -> NavigateResult:
        name, page = await self._page(tab)
        try:
            html = await page.content()
        except Exception as exc:
            return NavigateResult(ok=False, action="content", message=f"Falha ao obter HTML: {exc}", url=page.url, title=await page.title(), tab=name)
        return NavigateResult(ok=True, action="content", message="HTML obtido", url=page.url, title=await page.title(), tab=name, data={"html": html[:200000]})

    async def close_tab(self, tab: str) -> NavigateResult:
        await self.ensure_started()
        page = self._pages.pop(tab, None)
        if not page:
            return NavigateResult(ok=False, action="close", message=f"Aba nao existe: {tab}", tab=tab)
        try:
            await page.close()
        except Exception:
            pass
        if tab == self._default_tab:
            # recria default se fechou
            self._pages[self._default_tab] = await self._context.new_page()
        return NavigateResult(ok=True, action="close", message=f"Aba fechada: {tab}", tab=tab)

    async def back(self, tab: Optional[str] = None) -> NavigateResult:
        name, page = await self._page(tab)
        await page.go_back(wait_until="domcontentloaded")
        return NavigateResult(ok=True, action="back", message="Voltei", url=page.url, title=await page.title(), tab=name)

    async def forward(self, tab: Optional[str] = None) -> NavigateResult:
        name, page = await self._page(tab)
        await page.go_forward(wait_until="domcontentloaded")
        return NavigateResult(ok=True, action="forward", message="Avancei", url=page.url, title=await page.title(), tab=name)

    async def close(self):
        async with self._lock:
            for name, page in list(self._pages.items()):
                try:
                    await page.close()
                except Exception:
                    pass
            self._pages.clear()
            try:
                if self._context:
                    await self._context.close()
            except Exception:
                pass
            try:
                if self._browser:
                    await self._browser.close()
            except Exception:
                pass
            try:
                if self._pw:
                    await self._pw.stop()
            except Exception:
                pass
            self._pw = self._browser = self._context = None

    async def execute(self, command: dict) -> NavigateResult:
        """Executa um comando dict (compatÃ­vel com NavigateCommand)."""
        action = (command.get("action") or "").lower().strip()
        target = command.get("target") or ""
        value = command.get("value") or ""
        tab = command.get("tab")
        timeout = int(command.get("timeout_ms") or 10000)
        if action in {"open", "goto"}:
            return await self.open(target, tab=tab, timeout_ms=timeout)
        if action == "click":
            return await self.click(target, tab=tab, timeout_ms=timeout)
        if action == "type":
            return await self.type_text(target, value, tab=tab, timeout_ms=timeout, press_enter=bool(command.get("press_enter")))
        if action == "press":
            return await self.press(value or target, tab=tab)
        if action == "scroll":
            dy = int(command.get("dy") or (800 if (value or "down") == "down" else -800))
            if isinstance(value, str) and value.lower() in {"up", "cima"}:
                dy = -abs(dy)
            return await self.scroll(dy=dy, tab=tab)
        if action == "wait":
            ms = int(command.get("ms") or value or 1000)
            return await self.wait(ms=ms, tab=tab)
        if action == "screenshot":
            return await self.screenshot(tab=tab, path=target or None, full_page=bool(command.get("full_page")))
        if action == "extract":
            return await self.extract(selector=target or "body", tab=tab)
        if action == "content":
            return await self.content(tab=tab)
        if action == "close":
            return await self.close_tab(tab or self._default_tab)
        if action == "back":
            return await self.back(tab=tab)
        if action == "forward":
            return await self.forward(tab=tab)
        if action == "list_tabs":
            tabs = await self.list_tabs()
            return NavigateResult(ok=True, action="list_tabs", message="Abas listadas", data={"tabs": tabs})
        return NavigateResult(ok=False, action=action or "unknown", message=f"Acao desconhecida: {action}")
