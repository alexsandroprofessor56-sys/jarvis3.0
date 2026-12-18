"""Sistema de plugins dinamicos para o Jarvis.
Carrega ferramentas personalizadas de uma pasta 'plugins/' na raiz do projeto.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import config


def get_plugins_dir() -> Path:
    base = Path(getattr(config, "BASE_DIR", Path.home() / "jarvis"))
    p_dir = base / "plugins"
    p_dir.mkdir(parents=True, exist_ok=True)
    return p_dir


def load_dynamic_plugins() -> list:
    plugins = []
    p_dir = get_plugins_dir()
    if not p_dir.exists():
        return plugins

    for py_file in p_dir.glob("*.py"):
        if py_file.name.startswith("_"):
            continue
        module_name = f"jarvis_plugin_{py_file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, str(py_file))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = mod
                spec.loader.exec_module(mod)
                if hasattr(mod, "NAME") and hasattr(mod, "SCHEMA") and hasattr(mod, "run"):
                    plugins.append(mod)
        except Exception as exc:
            print(f"[plugins] Falha ao carregar plugin {py_file.name}: {exc}")
    return plugins
