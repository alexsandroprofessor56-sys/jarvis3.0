import os
import platform
import re
import shutil
import subprocess

NAME = "system_control"


def _no_window_kwargs() -> dict:
    if os.name != "nt":
        return {}
    kwargs = {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if flags:
        kwargs["creationflags"] = flags
    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        kwargs["startupinfo"] = startupinfo
    except Exception:
        pass
    return kwargs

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

IS_WINDOWS = os.name == "nt"
HAS_PACTL = shutil.which("pactl") is not None
HAS_BRIGHTNESSCTL = shutil.which("brightnessctl") is not None
HAS_POWERSHELL = shutil.which("powershell") is not None or shutil.which("pwsh") is not None
HAS_PYCAW = False
if IS_WINDOWS:
    try:
        from pycaw.pycaw import AudioUtilities

        HAS_PYCAW = True
    except Exception:
        AudioUtilities = None


def _pactl(*a: str) -> str:
    result = subprocess.run(["pactl", *a], capture_output=True, text=True, **_no_window_kwargs())
    if result.returncode != 0:
        return f"Falha ao ajustar o volume: {(result.stderr or '').strip()}"
    return "Volume ajustado."


def _windows_volume(action: str, value=None) -> str:
    if not HAS_PYCAW:
        return "Controle de volume do Windows indisponivel (instale pycaw)."
    try:
        device = AudioUtilities.GetSpeakers()
        volume = device.EndpointVolume
        current = float(volume.GetMasterVolumeLevelScalar() * 100)
        if action == "volume_up":
            pct = min(100, current + 10)
        elif action == "volume_down":
            pct = max(0, current - 10)
        elif action == "volume_set":
            try:
                pct = max(0, min(100, int(value)))
            except (TypeError, ValueError):
                pct = 50
        elif action == "mute":
            volume.SetMute(not volume.GetMute(), None)
            return "Audio alternado (mudo/ativo)."
        else:
            return f"Acao desconhecida: {action}"
        volume.SetMasterVolumeLevelScalar(pct / 100, None)
        return f"Volume ajustado para {pct:.0f} por cento."
    except Exception as exc:
        return f"Falha ao ajustar o volume: {exc}"


def _brightness(step: str, label: str) -> str:
    result = subprocess.run(["brightnessctl", "set", step], capture_output=True, text=True, **_no_window_kwargs())
    if result.returncode != 0:
        return f"Falha ao ajustar o brilho: {(result.stderr or '').strip()}"
    return f"Brilho {label}."


def _windows_brightness(step: str, label: str) -> str:
    """Best-effort Windows brightness control via WMI (internal laptop displays only).

    Uses PowerShell/WMI. Not executed during this task; returns clear errors when unavailable.
    """
    if not IS_WINDOWS:
        return "Ajuste de brilho do Windows indisponivel neste sistema."
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        return "Ajuste de brilho indisponivel: PowerShell nao encontrado."

    # Map brightnessctl-style steps to a delta. Supports "+10%" and "10%-".
    delta = 10
    m = re.search(r"([+-]?)(\d+)", step or "")
    if m:
        sign = m.group(1)
        try:
            delta = int(m.group(2))
        except Exception:
            delta = 10
        if sign == "-":
            delta = -abs(delta)
        elif sign == "+":
            delta = abs(delta)
        else:
            # "10%-" form means decrease
            if str(step).strip().endswith("-"):
                delta = -abs(delta)
            else:
                delta = abs(delta)
    # Fallback based on label
    if not m:
        delta = 10 if "aument" in (label or "") else -10

    script = r"""
$ErrorActionPreference = 'Stop'
$cur = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1 -ExpandProperty CurrentBrightness
$methods = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop | Select-Object -First 1
if ($null -eq $cur -or $null -eq $methods) { throw 'Monitor WMI brightness nao disponivel.' }
$delta = %DELTA%
$target = [int]$cur + [int]$delta
if ($target -lt 0) { $target = 0 }
if ($target -gt 100) { $target = 100 }
Invoke-CimMethod -InputObject $methods -MethodName WmiSetBrightness -Arguments @{Brightness=$target; Timeout=1} | Out-Null
Write-Output ("BRIGHTNESS=" + $target)
""".strip().replace("%DELTA%", str(delta))

    try:
        result = subprocess.run(
            [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=10,
            **_no_window_kwargs(),
        )
    except Exception as exc:
        return f"Falha ao ajustar o brilho no Windows: {exc}"

    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        # Common on desktops/external monitors
        if "not supported" in err.lower() or "nao disponivel" in err.lower() or "not found" in err.lower():
            return "Ajuste de brilho indisponivel neste monitor (WMI nao suportado)."
        return f"Falha ao ajustar o brilho no Windows: {err or f'codigo {result.returncode}'}"

    out = (result.stdout or "").strip()
    m2 = re.search(r"BRIGHTNESS=(\d+)", out)
    if m2:
        return f"Brilho {label} para {m2.group(1)}%."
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
        disk_root = os.path.abspath(os.sep)
        if IS_WINDOWS:
            disk_root = os.environ.get("SystemDrive", "C:") + "\\"
        du = psutil.disk_usage(disk_root)
        return (
            f"Sistema {platform.system()}. CPU em {psutil.cpu_percent(interval=0.3):.0f} por cento. "
            f"Memoria em {vm.percent:.0f} por cento. Disco em {du.percent:.0f} por cento usado."
        )

    if action in {"brightness_up", "brightness_down"}:
        # Windows: try WMI via PowerShell (best-effort; may not work on external monitors).
        if IS_WINDOWS and not HAS_BRIGHTNESSCTL:
            if action == "brightness_up":
                return _windows_brightness("+10%", "aumentado")
            return _windows_brightness("10%-", "diminuido")

        if not HAS_BRIGHTNESSCTL:
            if IS_WINDOWS:
                return "Ajuste de brilho indisponivel: brightnessctl nao encontrado e WMI nao disponivel."
            return "Ajuste de brilho indisponivel neste sistema."
        if action == "brightness_up":
            return _brightness("+10%", "aumentado")
        return _brightness("10%-", "diminuido")

    if IS_WINDOWS:
        return _windows_volume(action, value)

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

