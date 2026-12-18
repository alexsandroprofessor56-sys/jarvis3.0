"""Inteligencia DOM via Playwright (sync).

Permite abrir paginas, ler estrutura, localizar elementos e interagir sem coordenadas.
Projetado para uso local/autonomo do Jarvis.

Obs: requer `playwright` e navegadores instalados (`playwright install`).
"""

from __future__ import annotations

from typing import Any, Optional

from .models import BBox, DomElement, NavigateResult


class DomSession:
    """Sessao Playwright simples (sync). Uma aba principal."""

    def __init__(self, headless: bool = False):
        self.headless = headless
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None

    def _ensure_page(self):
        if self._page is not None:
            return self._page
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:
            raise RuntimeError(
                "playwright nao esta instalado. Instale com: pip install playwright && playwright install"
            ) from exc
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._context = self._browser.new_context(viewport={"width": 1366, "height": 768})
        self._page = self._context.new_page()
        return self._page

    @property
    def page(self):
        return self._ensure_page()

    def goto(self, url: str, timeout_ms: int = 15000) -> NavigateResult:
        page = self._ensure_page()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
        return NavigateResult(
            ok=True, action="goto", message="Pagina carregada", url=page.url, title=page.title(), tab="main"
        )

    def title(self) -> str:
        return self.page.title()

    def url(self) -> str:
        return self.page.url

    def content_summary(self, max_chars: int = 4000) -> str:
        page = self._ensure_page()
        try:
            text = page.inner_text("body")
        except Exception:
            text = page.content()
        text = " ".join((text or "").split())
        return text[:max_chars]

    def list_elements(self, limit: int = 50) -> list[DomElement]:
        """Lista elementos interativos visiveis (links, botoes, inputs)."""
        page = self._ensure_page()
        js = r"""
        () => {
          const sels = [
            'a[href]', 'button', 'input', 'textarea', 'select',
            '[role="button"]', '[role="link"]', '[onclick]'
          ];
          const nodes = Array.from(document.querySelectorAll(sels.join(',')));
          const visible = (el) => {
            const r = el.getBoundingClientRect();
            const s = window.getComputedStyle(el);
            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
          };
          const pick = (el) => {
            const r = el.getBoundingClientRect();
            const attrs = {};
            for (const a of ['id','name','type','placeholder','aria-label','class','href','role','value']) {
              if (el.getAttribute(a)) attrs[a] = el.getAttribute(a);
            }
            let selector = '';
            if (el.id) selector = '#' + CSS.escape(el.id);
            else if (el.getAttribute('name')) selector = `${el.tagName.toLowerCase()}[name="${el.getAttribute('name')}"]`;
            else if (el.getAttribute('aria-label')) selector = `${el.tagName.toLowerCase()}[aria-label="${el.getAttribute('aria-label')}"]`;
            return {
              tag: el.tagName.toLowerCase(),
              text: (el.innerText || el.value || '').trim().slice(0,120),
              selector,
              role: el.getAttribute('role') || '',
              name: el.getAttribute('aria-label') || el.getAttribute('name') || '',
              href: el.getAttribute('href') || '',
              visible: true,
              bbox: {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)},
              attributes: attrs
            };
          };
          return nodes.filter(visible).slice(0, 200).map(pick);
        }
        """
        try:
            raw = page.evaluate(js)
        except Exception:
            return []
        elements: list[DomElement] = []
        for item in raw or []:
            bbox = item.get("bbox") or {}
            elements.append(
                DomElement(
                    tag=item.get("tag", ""),
                    text=item.get("text", ""),
                    selector=item.get("selector", ""),
                    role=item.get("role", ""),
                    name=item.get("name", ""),
                    href=item.get("href", ""),
                    bbox=BBox(x=bbox.get("x", 0), y=bbox.get("y", 0), w=bbox.get("w", 0), h=bbox.get("h", 0)),
                    visible=bool(item.get("visible", True)),
                    attributes=item.get("attributes") or {},
                )
            )
        # dedupe simples por (tag,text,selector)
        seen = set()
        uniq = []
        for el in elements:
            k = (el.tag, el.text, el.selector, el.href)
            if k in seen:
                continue
            seen.add(k)
            uniq.append(el)
            if len(uniq) >= limit:
                break
        return uniq

    def find_by_text(self, text: str, exact: bool = False, limit: int = 10) -> list[DomElement]:
        text_l = text.lower().strip()
        matches = []
        for el in self.list_elements(limit=200):
            hay = (el.text or el.name or "").lower().strip()
            if not hay:
                continue
            ok = (hay == text_l) if exact else (text_l in hay)
            if ok:
                matches.append(el)
                if len(matches) >= limit:
                    break
        return matches

    def click(self, target: str, timeout_ms: int = 8000) -> NavigateResult:
        """Clica por seletor CSS; se falhar, tenta por texto."""
        page = self._ensure_page()
        try:
            page.locator(target).first.click(timeout=timeout_ms)
            return NavigateResult(ok=True, action="click", message=f"Cliquei em {target}", url=page.url, title=page.title(), tab="main")
        except Exception:
            pass
        # fallback por texto
        try:
            page.get_by_text(target, exact=False).first.click(timeout=timeout_ms)
            return NavigateResult(ok=True, action="click", message=f"Cliquei no texto {target}", url=page.url, title=page.title(), tab="main")
        except Exception as exc:
            return NavigateResult(ok=False, action="click", message=f"Falha ao clicar em {target}: {exc}", url=page.url, title=page.title(), tab="main")

    def fill(self, selector: str, value: str, timeout_ms: int = 8000) -> NavigateResult:
        page = self._ensure_page()
        try:
            loc = page.locator(selector).first
            loc.fill(value, timeout=timeout_ms)
            return NavigateResult(ok=True, action="type", message=f"Preenchi {selector}", url=page.url, title=page.title(), tab="main")
        except Exception as exc:
            return NavigateResult(ok=False, action="type", message=f"Falha ao preencher {selector}: {exc}", url=page.url, title=page.title(), tab="main")

    def press(self, key: str) -> NavigateResult:
        page = self._ensure_page()
        try:
            page.keyboard.press(key)
            return NavigateResult(ok=True, action="press", message=f"Tecla {key}", url=page.url, title=page.title(), tab="main")
        except Exception as exc:
            return NavigateResult(ok=False, action="press", message=f"Falha ao pressionar {key}: {exc}", url=page.url, title=page.title(), tab="main")

    def scroll(self, dy: int = 800) -> NavigateResult:
        page = self._ensure_page()
        page.mouse.wheel(0, dy)
        return NavigateResult(ok=True, action="scroll", message=f"Scroll {dy}", url=page.url, title=page.title(), tab="main")

    def screenshot(self, path: Optional[str] = None) -> NavigateResult:
        page = self._ensure_page()
        if not path:
            from pathlib import Path
            import time
            base = Path.home() / ".local" / "share" / "jarvis" / "captures"
            base.mkdir(parents=True, exist_ok=True)
            path = str(base / f"page_{int(time.time()*1000)}.png")
        page.screenshot(path=path, full_page=False)
        return NavigateResult(ok=True, action="screenshot", message="Screenshot da pagina", url=page.url, title=page.title(), tab="main", screenshot=path)

    def extract(self, selector: str = "body", max_chars: int = 4000) -> NavigateResult:
        page = self._ensure_page()
        try:
            text = page.inner_text(selector)
        except Exception:
            try:
                text = page.locator(selector).first.inner_text()
            except Exception as exc:
                return NavigateResult(ok=False, action="extract", message=f"Falha ao extrair: {exc}", url=page.url, title=page.title(), tab="main")
        text = " ".join((text or "").split())[:max_chars]
        return NavigateResult(ok=True, action="extract", message="Texto extraido", url=page.url, title=page.title(), tab="main", data={"text": text})

    def back(self) -> NavigateResult:
        page = self._ensure_page()
        page.go_back(wait_until="domcontentloaded")
        return NavigateResult(ok=True, action="back", message="Voltei", url=page.url, title=page.title(), tab="main")

    def forward(self) -> NavigateResult:
        page = self._ensure_page()
        page.go_forward(wait_until="domcontentloaded")
        return NavigateResult(ok=True, action="forward", message="Avancei", url=page.url, title=page.title(), tab="main")

    def close(self) -> None:
        try:
            if self._context:
                self._context.close()
        except Exception:
            pass
        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._page = self._context = self._browser = self._pw = None
