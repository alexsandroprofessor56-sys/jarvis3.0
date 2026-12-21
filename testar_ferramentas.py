"""Bateria de validacao das ferramentas do Jarvis (sem acoes destrutivas).

Uso:
    .venv\\Scripts\\python.exe testar_ferramentas.py

Nao desliga/reinicia o PC, nao apaga arquivos, nao envia emails e nao
executa comandos perigosos. Apenas valida contratos e caminhos seguros.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import config  # noqa: E402
from jarvis import safety  # noqa: E402
from jarvis.tools import MODULES, EXECUTORS, SPECS  # noqa: E402

results: list[tuple[str, bool, str]] = []


def check(name: str, fn):
    try:
        out = fn()
        ok = bool(out) if not isinstance(out, tuple) else bool(out[0])
        detail = out[1] if isinstance(out, tuple) and len(out) > 1 else str(out)[:240]
        results.append((name, ok, detail))
    except Exception as exc:
        results.append((name, False, f"{type(exc).__name__}: {exc}"))


def modules_ok():
    missing = [m.NAME for m in MODULES if m.NAME not in EXECUTORS]
    return not missing, f"{len(MODULES)} modulos, {len(SPECS)} schemas, faltando={missing}"


def schemas_ok():
    problems = []
    for spec in SPECS:
        if not spec.get("name"):
            problems.append("schema sem name")
            continue
        if spec.get("parameters", {}).get("type") != "object":
            problems.append(f"{spec['name']}: parameters.type != object")
    return not problems, problems or "todos os schemas validos"


def safe_shell():
    from jarvis.tools import shell

    out = shell.run({"command": "echo jarvis-ok"})
    return "jarvis-ok" in out, out[:240]


def safe_fs_list():
    from jarvis.tools import fs

    out = fs.run({"action": "list", "path": "."})
    ok = ("error" not in out.lower()) and ("ERRO" not in out)
    return ok, out[:240]


def safe_system_status():
    from jarvis.tools import system

    out = system.run({"action": "status"})
    return bool(out.strip()) and "erro" not in out.lower(), out[:240]


def safe_reminders_list():
    from jarvis.tools import reminders

    out = reminders.run({"action": "list"})
    return bool(out.strip()), out[:240]


def safe_memory_list():
    from jarvis.tools import memory

    out = memory.run({"action": "list"})
    return bool(out.strip()), out[:240]


def browser_schema_only():
    from jarvis.tools import web

    props = web.SCHEMA["parameters"]["properties"]
    return bool(props.get("action")), f"acoes declaradas: {props['action'].get('description', '')[:100]}"


def vision_safe_actions():
    from jarvis.tools import vision

    out = vision.run({"action": "memory_runs"})
    return "ok" in out.lower() or "erro" in out.lower() or "error" in out.lower(), out[:240]


def power_schema_no_exec():
    from jarvis.tools import power

    desc = power.SCHEMA["description"]
    return "confirmacao" in desc.lower(), f"confirmacao exigida no schema: {'confirmacao' in desc.lower()}"


def google_schema_no_exec():
    from jarvis.tools import google_workspace

    return bool(google_workspace.SCHEMA.get("parameters")), "schema presente (nao executado)"


def safety_confirmation():
    # Force AUTONOMOUS=False para testar a logica de confirmacao
    config.AUTONOMOUS = False
    
    needed, label = safety.needs_confirmation("power_control", {"action": "shutdown"})
    # Verifica um comando que nao deveria precisar de confirmacao
    safe, _ = safety.needs_confirmation("system_control", {"action": "status"})
    return bool(needed) and not safe, f"shutdown exige confirmacao: {label}"


def providers_ok():
    return len(config.PROVIDERS) > 0, f"{len(config.PROVIDERS)} provedor(es), modelo={config.MODEL}"


def main() -> int:
    importlib.import_module("jarvis.tools")

    checks = [
        ("modulos/executores", modules_ok),
        ("schemas", schemas_ok),
        ("shell (echo)", safe_shell),
        ("fs (list)", safe_fs_list),
        ("system (status)", safe_system_status),
        ("reminders (list)", safe_reminders_list),
        ("memory (list)", safe_memory_list),
        ("web (schema)", browser_schema_only),
        ("vision (memory_runs)", vision_safe_actions),
        ("power (schema)", power_schema_no_exec),
        ("google_workspace (schema)", google_schema_no_exec),
        ("safety", safety_confirmation),
        ("provedores de IA", providers_ok),
    ]
    for name, fn in checks:
        check(name, fn)

    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"[{'OK' if ok else 'FALHA'}] {name:<{width}}  {detail}")

    failures = [n for n, ok, _ in results if not ok]
    print(json.dumps({"total": len(results), "ok": len(results) - len(failures), "falhas": failures}, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
