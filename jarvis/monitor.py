"""Monitoramento proativo de recursos do sistema (RAM, CPU e temperatura).

Thread daemon que amostra o psutil a cada 10 segundos e emite alertas curtos
em portugues quando um limite e cruzado. Funciona sem sensor de temperatura e
degrada silenciosamente se o psutil estiver indisponivel ou falhar.

O monitor so é iniciado quando JARVIS_PROACTIVE_MONITOR estiver habilitado
(padrao 0), para nao interferir em testes nem no uso normal.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

try:
    import psutil
except Exception:  # pragma: no cover - psutil é opcional em alguns ambientes
    psutil = None

SAMPLE_INTERVAL_SEC = 10
ALERT_COOLDOWN_SEC = 120
RAM_THRESHOLD_PCT = 85
TEMP_THRESHOLD_C = 80
CPU_THRESHOLD_PCT = 100
CPU_SUSTAINED_SEC = 30
ENABLE_ENV = "JARVIS_PROACTIVE_MONITOR"


def is_enabled() -> bool:
    """Flag de opt-in do monitoramento proativo (desligada por padrao)."""
    return os.getenv(ENABLE_ENV, "0").strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Sample:
    """Leitura pontual de recursos. Valores None significam 'indisponivel'."""

    ram_percent: Optional[float] = None
    cpu_percent: Optional[float] = None
    temp_c: Optional[float] = None


def format_ram_alert(percent: float) -> str:
    return (
        f"Alex, atencao: memoria em {int(round(percent))} por cento. "
        "Risco de travamento."
    )


def format_temp_alert(temp_c: float) -> str:
    return (
        f"Alex, atencao: processador em {int(round(temp_c))} graus. "
        "Risco de superaquecimento."
    )


def format_cpu_alert(percent: float) -> str:
    return (
        f"Alex, atencao: processador em {int(round(percent))} por cento "
        "por mais de trinta segundos. Sistema sob alto estresse."
    )


def _read_temperature(ps) -> Optional[float]:
    """Maior temperatura de CPU/Core reportada, ou None se indisponivel."""
    try:
        sensors = ps.sensors_temperatures() or {}
    except Exception:
        return None

    preferred = []
    all_values = []
    for name, entries in sensors.items():
        values = []
        for entry in entries or []:
            current = getattr(entry, "current", None)
            if current is None and isinstance(entry, dict):
                current = entry.get("current")
            if current is None:
                continue
            try:
                values.append(float(current))
            except (TypeError, ValueError):
                continue
        all_values.extend(values)
        lowered = str(name).lower()
        if any(k in lowered for k in ("cpu", "core", "package")):
            preferred.extend(values)

    chosen = preferred or all_values
    return max(chosen) if chosen else None


def read_sample() -> Sample:
    """Le os recursos com psutil; cada leitura falha isoladamente."""
    sample = Sample()
    if psutil is None:
        return sample

    try:
        sample.ram_percent = float(psutil.virtual_memory().percent)
    except Exception:
        pass
    try:
        sample.cpu_percent = float(psutil.cpu_percent(interval=None))
    except Exception:
        pass
    sample.temp_c = _read_temperature(psutil)
    return sample


class ResourceMonitor:
    """Amostra recursos e avisa uma vez por cruzamento de limite.

    A coleta roda em thread daemon; ``check`` tambem pode ser chamado
    diretamente (com ``now`` explicito) para testes sem threads.
    """

    def __init__(
        self,
        interval: float = SAMPLE_INTERVAL_SEC,
        cooldown: float = ALERT_COOLDOWN_SEC,
        on_alert: Optional[Callable[[str], None]] = None,
    ):
        self.interval = float(interval)
        self.cooldown = float(cooldown)
        self.on_alert = on_alert
        self._thread = None
        self._stop_event = threading.Event()
        self._above = {"ram": False, "temp": False, "cpu": False}
        self._last_alert = {}
        self._cpu_since = None

    def _transition(self, key, active, message, now) -> Optional[str]:
        """Dispara apenas na subida do limite, respeitando o cooldown."""
        if not active:
            self._above[key] = False
            return None
        was_above = self._above[key]
        self._above[key] = True
        if was_above:
            return None
        last = self._last_alert.get(key)
        if last is not None and (now - last) < self.cooldown:
            return None
        self._last_alert[key] = now
        return message

    def check(self, sample: Sample, now: Optional[float] = None) -> list[str]:
        """Avalia uma amostra e devolve os alertas devidos (texto puro)."""
        if now is None:
            now = time.monotonic()
        alerts = []

        ram = sample.ram_percent
        ram_active = ram is not None and ram > RAM_THRESHOLD_PCT
        alert = self._transition(
            "ram", ram_active, format_ram_alert(ram) if ram is not None else "", now
        )
        if alert:
            alerts.append(alert)

        temp = sample.temp_c
        temp_active = temp is not None and temp > TEMP_THRESHOLD_C
        alert = self._transition(
            "temp", temp_active, format_temp_alert(temp) if temp is not None else "", now
        )
        if alert:
            alerts.append(alert)

        cpu = sample.cpu_percent
        if cpu is not None and cpu >= CPU_THRESHOLD_PCT:
            if self._cpu_since is None:
                self._cpu_since = now
            cpu_active = (now - self._cpu_since) > CPU_SUSTAINED_SEC
        else:
            self._cpu_since = None
            cpu_active = False
        alert = self._transition(
            "cpu", cpu_active, format_cpu_alert(cpu) if cpu is not None else "", now
        )
        if alert:
            alerts.append(alert)

        return alerts

    def _emit(self, text: str):
        callback = self.on_alert
        if callback is None:
            return
        try:
            callback(text)
        except Exception:
            pass

    def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                for alert in self.check(read_sample()):
                    self._emit(alert)
            except Exception:
                pass
            self._stop_event.wait(self.interval)

    def start(self, on_alert: Optional[Callable[[str], None]] = None):
        if on_alert is not None:
            self.on_alert = on_alert
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="jarvis-resource-monitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        thread = self._thread
        if (
            thread is not None
            and thread is not threading.current_thread()
            and thread.is_alive()
        ):
            thread.join(timeout=2.0)
        self._thread = None
