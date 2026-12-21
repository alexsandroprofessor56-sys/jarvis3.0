import config
from . import _ctx, appbuilder, fs, google_workspace, memory, power, reminders, shell, system, web, web_read, window_control
from jarvis.plugins import load_dynamic_plugins

MODULES = [shell, fs, web, power, system, appbuilder, memory, reminders, web_read, google_workspace, window_control]

# Carregar plugins dinamicos da pasta plugins/
try:
    for plugin in load_dynamic_plugins():
        MODULES.append(plugin)
        print(f"[tools] Plugin dinamico carregado: {plugin.NAME}")
except Exception as _plugin_exc:
    print(f"[tools] Erro ao carregar plugins dinamicos: {_plugin_exc}")

# Modulo de visao/navegacao autonoma (opcional). Import isolado para nao
# quebrar o Jarvis caso dependencias do modulo estejam ausentes.
try:
    from . import vision as vision_tool

    MODULES.append(vision_tool)
except Exception as _vision_exc:
    print(f"[tools] modulo vision desabilitado: {_vision_exc}")

SPECS = [m.SCHEMA for m in MODULES]
EXECUTORS = {m.NAME: m.run for m in MODULES}


def configure(client, codegen_model: str) -> None:
    _ctx.state["client"] = client
    _ctx.state["codegen_model"] = codegen_model


def execute(name: str, args: dict) -> str:
    executor = EXECUTORS.get(name)
    if executor is None:
        return f"Ferramenta desconhecida: {name}"
    if args is None:
        args = {}
    try:
        return executor(args)
    except Exception as exc:
        return f"Erro na ferramenta {name}: {exc}"
