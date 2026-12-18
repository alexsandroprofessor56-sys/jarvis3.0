"""Agente autonomo de navegacao com autocorrecao.

Estratégia:
- Recebe um objetivo (goal).
- Usa o LLM do Jarvis (quando disponivel) para propor o proximo passo em JSON.
- Executa via Navigator (Playwright) ou analise de tela.
- Registra sucesso/erro na memoria operacional.
- Em falha, tenta estrategia alternativa (replanejar / voltar / scroll / screenshot).

Funciona em modo degradado sem LLM: executa passos simples baseados em heuristica.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Optional

from .memory import OperationalMemory
from .models import AgentPlan, AgentStep, NavigateResult
from .navigator import Navigator


SYSTEM_HINT = """Voce e um agente de navegacao autonoma.
Responda SOMENTE com JSON valido (sem markdown) no formato:
{"action":"open|goto|click|type|press|scroll|wait|screenshot|extract|back|done|fail","target":"","value":"","tab":"main","reason":"...","done":false}
Regras:
- Use "open" para ir a uma URL.
- Use "click" com texto visivel ou seletor CSS.
- Use "type" com target=seletor (ou placeholder) e value=texto a digitar.
- Use "extract" para ler conteudo da pagina.
- Use "done" quando objetivo concluido, com reason resumindo o resultado.
- Use "fail" se nao for possivel continuar.
- Seja conservador: um passo por vez.
"""


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    # tenta bloco direto
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    return {}


class VisionAgent:
    def __init__(self, navigator: Optional[Navigator] = None, memory: Optional[OperationalMemory] = None, headless: bool = False):
        self.navigator = navigator or Navigator(headless=headless)
        self.memory = memory or OperationalMemory()
        self._brain = None  # lazy

    def _get_brain(self):
        if self._brain is not None:
            return self._brain
        try:
            from jarvis.brain import Jarvis  # type: ignore

            # confirm automatico: agente so navega; acoes destrutivas reais passam pelo safety do jarvis
            self._brain = Jarvis(confirm=lambda q: False)
            return self._brain
        except Exception:
            self._brain = None
            return None

    async def _llm_next_step(self, goal: str, history: list[dict[str, Any]], page_snapshot: str) -> dict[str, Any]:
        brain = self._get_brain()
        if brain is None:
            return {}
        prompt = (
            SYSTEM_HINT
            + "\nOBJETIVO: " + goal
            + "\nHISTORICO (ultimos passos): " + json.dumps(history[-6:], ensure_ascii=False)
            + "\nSNAPSHOT_PAGINA: " + page_snapshot[:3000]
            + "\nResponda o proximo passo em JSON."
        )
        # Jarvis.respond é sincrono; roda em thread para não bloquear loop async
        def _call():
            # Usar o cliente diretamente para evitar poluir histórico principal com toolcalls do jarvis
            client = getattr(brain, "_client", None)
            provider = getattr(brain, "_provider", None)
            if client is None or provider is None:
                return brain.respond(prompt)
            resp = client.chat.completions.create(
                model=provider.get("model"),
                messages=[
                    {"role": "system", "content": SYSTEM_HINT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
            )
            return (resp.choices[0].message.content or "").strip()

        text = await asyncio.to_thread(_call)
        return _extract_json(text)

    async def _page_snapshot(self, tab: str = "main") -> str:
        try:
            res = await self.navigator.extract("body", tab=tab, max_chars=2500)
            if res.ok:
                url = res.url or ""
                title = res.title or ""
                text = (res.data or {}).get("text", "")
                return f"URL: {url}\nTITLE: {title}\nTEXT: {text}"
        except Exception:
            pass
        return ""

    def _heuristic_step(self, goal: str, step_index: int) -> dict[str, Any]:
        g = goal.strip()
        gl = g.lower()
        # heuristicas simples
        url_match = re.search(r"https?://\S+", g)
        if url_match and step_index == 0:
            return {"action": "open", "target": url_match.group(0), "reason": "URL detectada no objetivo"}
        if step_index == 0:
            # se parece "pesquise X" / "buscar X"
            m = re.search(r"(?:pesquise|pesquisar|buscar|busque|procure|procurar)\s+(?:por\s+)?(.+)", gl)
            if m:
                query = m.group(1).strip()
                return {"action": "open", "target": f"https://www.google.com/search?q={query}", "reason": "Pesquisa web"}
            # se menciona youtube
            m = re.search(r"youtube\s+(?:sobre\s+)?(.+)", gl)
            if m:
                query = m.group(1).strip()
                return {"action": "open", "target": f"https://www.youtube.com/results?search_query={query}", "reason": "Pesquisa no YouTube"}
        if step_index == 1:
            return {"action": "extract", "target": "body", "reason": "Ler conteudo da pagina"}
        return {"action": "done", "reason": "Objetivo simples concluido (modo heuristico)", "done": True}

    async def run_goal(self, goal: str, max_steps: int = 8, tab: str = "main") -> AgentPlan:
        await self.navigator.ensure_started()
        run_id = self.memory.start_run(goal)
        history: list[dict[str, Any]] = []
        steps: list[AgentStep] = []
        done = False
        summary = ""

        for i in range(1, max_steps + 1):
            snapshot = await self._page_snapshot(tab=tab)
            # tenta LLM; fallback heuristico
            cmd = await self._llm_next_step(goal, history, snapshot)
            if not cmd or not cmd.get("action"):
                cmd = self._heuristic_step(goal, i - 1)

            action = (cmd.get("action") or "").lower().strip()
            target = cmd.get("target") or ""
            value = cmd.get("value") or ""
            reason = cmd.get("reason") or ""

            if action in {"done"}:
                done = True
                summary = reason or "Concluido."
                steps.append(AgentStep(step=i, action="done", reasoning=reason, ok=True, result=summary))
                history.append({"step": i, "action": "done", "ok": True, "reason": reason})
                break
            if action in {"fail"}:
                summary = reason or "Falhou."
                steps.append(AgentStep(step=i, action="fail", reasoning=reason, ok=False, result=summary))
                history.append({"step": i, "action": "fail", "ok": False, "reason": reason})
                break

            exec_cmd = {"action": action, "target": target, "value": value, "tab": cmd.get("tab") or tab}
            result = await self.navigator.execute(exec_cmd)
            ok = bool(result.ok)
            msg = result.message or ""
            steps.append(AgentStep(step=i, action=action, target=target, reasoning=reason, ok=ok, result=msg))
            history.append({"step": i, "action": action, "target": target, "ok": ok, "message": msg, "url": result.url})

            # memoria operacional
            try:
                if ok:
                    self.memory.upsert_strategy(
                        key=f"goal:{goal[:80]}",
                        value=json.dumps(exec_cmd, ensure_ascii=False),
                        success=True,
                        meta={"url": result.url, "action": action},
                    )
                else:
                    self.memory.record_error(
                        key=f"action:{action}",
                        error=msg,
                        meta={"goal": goal, "target": target, "url": result.url},
                    )
            except Exception:
                pass

            # autocorrecao simples: se falhou, tenta uma manobra alternativa
            if not ok:
                recovered = await self._try_recover(action, target, value, tab)
                history.append({"step": i, "action": "recover", "ok": recovered.ok, "message": recovered.message})
                if not recovered.ok:
                    # segunda tentativa: scroll + screenshot para dar contexto
                    await self.navigator.scroll(dy=500, tab=tab)
                    await self.navigator.screenshot(tab=tab)
                # segue loop para replanejar
                continue

            # se extraiu texto e objetivo parece informacional, finalize
            if action == "extract":
                text = ((result.data or {}).get("text") or "").strip()
                if text:
                    # Heuristica: se objetivo pede "pesquise/veja/abra", retornar resumo curto e concluir
                    if any(k in goal.lower() for k in ("pesquise", "pesquisar", "buscar", "procure", "noticia", "veja", "resuma")):
                        done = True
                        summary = f"Pagina: {result.title}. Conteudo: {text[:400]}"
                        steps.append(AgentStep(step=i + 1, action="done", reasoning="Conteudo extraido", ok=True, result=summary))
                        break

        if not done and not summary:
            summary = "Limite de passos atingido sem conclusao definitiva."
        status = "done" if done else "stopped"
        self.memory.finish_run(run_id, status, [s.model_dump() for s in steps], summary)
        return AgentPlan(goal=goal, steps=steps, done=done, summary=summary)

    async def _try_recover(self, action: str, target: str, value: str, tab: str) -> NavigateResult:
        """Tenta uma estrategia alternativa basica."""
        try:
            if action == "click":
                # tenta scroll e clicar por texto parcial
                await self.navigator.scroll(dy=400, tab=tab)
                if target:
                    short = target.split()[0][:20]
                    return await self.navigator.click(short, tab=tab)
            if action == "type":
                # tenta clicar no campo e digitar via teclado
                if target:
                    await self.navigator.click(target, tab=tab)
                return await self.navigator.press("Enter", tab=tab)
            if action in {"open", "goto"}:
                await self.navigator.wait(ms=1000, tab=tab)
                return await self.navigator.open(target, tab=tab)
        except Exception as exc:
            return NavigateResult(ok=False, action="recover", message=f"recover falhou: {exc}", tab=tab)
        return NavigateResult(ok=False, action="recover", message="sem estrategia de recuperacao", tab=tab)
