import platform
import shutil
import subprocess

NAME = "system_control"

SCHEMA = {
    "name": NAME,
    "description": (
        "Controle do sistema. Acoes: volume_up, volume_down, volume_set (0-100), mute, "
        "brightness_up, brightness_down, info (uso de CPU, memoria, disco e uptime), "
        "time (data e hora atuais)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "volume_up | volume_down | volume_set | mute | brightness_up | brightness_down | info | time",
            },
            "value": {"type": "integer", "description": "Valor para volume_set (0-100)."},
        },
        "required": ["action"],
    },
}

HAS_PACTL = shutil.which("pactl") is not None
HAS_BRIGHTNESSCTL = shutil.which("brightnessctl") is not None


def _pactl(*a: str) -> str:
    result = subprocess.run(["pactl", *a], capture_output=True, text=True)
    if result.returncode != 0:
        return f"Falha ao ajustar o volume: {(result.stderr or '').strip()}"
    return "Volume ajustado."


def _brightness(step: str, label: str) -> str:
    result = subprocess.run(["brightnessctl", "set", step], capture_output=True, text=True)
    if result.returncode != 0:
        return f"Falha ao ajustar o brilho: {(result.stderr or '').strip()}"
    return f"Brilho {label}."


def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()
    value = args.get("value")

    if action == "time":
        from datetime import datetime
        now = datetime.now()
        return now.strftime("Agora sao %H:%M de %d/%m/%Y.")

    if action == "info":
        try:
            import psutil
        except Exception as exc:
            return f"psutil indisponivel: {exc}"
        vm = psutil.virtual_memory()
        du = psutil.disk_usage("/")
        return (
            f"Sistema {platform.system()}. CPU em {psutil.cpu_percent(interval=0.3):.0f} por cento. "
            f"Memoria em {vm.percent:.0f} por cento. Disco em {du.percent:.0f} por cento usado."
        )

    if action in {"brightness_up", "brightness_down"}:
        if not HAS_BRIGHTNESSCTL:
            return "Ajuste de brilho indisponivel (instale brightnessctl)."
        if action == "brightness_up":
            return _brightness("+10%", "aumentado")
        return _brightness("10%-", "diminuido")

    if not HAS_PACTL:
        return "pactl nao encontrado; controle de volume indisponivel."

    if action == "volume_up":
        return _pactl("set-sink-volume", "@DEFAULT_SINK@", "+10%")
    if action == "volume_down":
        return _pactl("set-sink-volume", "@DEFAULT_SINK@", "-10%")
    if action == "volume_set":
        try:
            pct = max(0, min(100, int(value)))
        except (TypeError, ValueError):
            pct = 50
        return _pactl("set-sink-volume", "@DEFAULT_SINK@", f"{pct}%")
    if action == "mute":
        return _pactl("set-sink-mute", "@DEFAULT_SINK@", "toggle")

    return f"Acao desconhecida: {action}"
