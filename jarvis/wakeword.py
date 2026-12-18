"""Wake word dedicado (openWakeWord) para o Jarvis.

Roda um modelo ONNX pequeno em CPU, separado do STT (Whisper), escutando
continuamente apenas pela palavra-chave. Isso evita transcrever todo o ruido
de fundo e reduz a latencia de ativacao.

Fallback: se openWakeWord/modelo indisponivel, o chamador continua usando a
deteccao por texto (`_wake_split`) existente.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

import numpy as np

import config

_FRAME = 1280  # amostras por inferencia exigidas pelo openWakeWord


class WakeWordDetector:
    """Detector de palavra-chave em streaming (bloqueante, com timeout)."""

    def __init__(
        self,
        samplerate: int = 16000,
        threshold: Optional[float] = None,
        cooldown: Optional[float] = None,
        model_name: Optional[str] = None,
    ):
        self.samplerate = int(samplerate)
        self.threshold = float(
            threshold
            if threshold is not None
            else getattr(config, "WAKE_WORD_THRESHOLD", 0.5)
        )
        self.cooldown = float(
            cooldown
            if cooldown is not None
            else getattr(config, "WAKE_WORD_COOLDOWN", 2.0)
        )
        self.model_name = (model_name or getattr(config, "WAKE_WORD_MODEL", "hey_jarvis")).lower()
        self._model = None
        self._last_trigger = 0.0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def available(self) -> bool:
        """Verifica se openWakeWord está instalado (sem carregar modelo)."""
        try:
            import importlib.util

            return importlib.util.find_spec("openwakeword") is not None
        except Exception:
            return False

    def _get_model(self):
        if self._model is not None:
            return self._model
        import openwakeword
        from openwakeword.model import Model

        # Filtra pelo NOME DO ARQUIVO (o caminho contem "Jarvis/jarvis" e
        # casaria com tudo se filtrassemos a string completa).
        paths = [
            p
            for p in openwakeword.get_pretrained_model_paths()
            if self.model_name in os.path.basename(p).lower()
        ]
        if not paths:
            raise RuntimeError(f"Modelo wake word nao encontrado: {self.model_name}")
        print("(carregando wake word: %s...)" % self.model_name, flush=True)
        self._model = Model(wakeword_model_paths=paths, vad_threshold=0.0)
        print("(wake word pronto)", flush=True)
        return self._model

    # ------------------------------------------------------------------
    def wait_for_wake(
        self,
        timeout: Optional[float] = None,
        stop_check: Optional[Callable[[], bool]] = None,
    ) -> Optional[str]:
        """Escuta ate detectar a palavra-chave.

        Args:
            timeout: tempo maximo de espera em segundos (None = sem limite).
            stop_check: callback que retorna True para abortar a espera.

        Returns:
            Nome do modelo detectado (ex.: 'hey_jarvis_v0.1') ou None.
        """
        import sounddevice as sd

        model = self._get_model()
        deadline = time.time() + timeout if timeout else None
        buf = np.empty(0, dtype=np.int16)

        with sd.InputStream(
            samplerate=self.samplerate,
            channels=1,
            dtype="int16",
            blocksize=_FRAME,
        ) as stream:
            while True:
                if stop_check is not None and stop_check():
                    return None
                if deadline is not None and time.time() >= deadline:
                    return None
                data, _overflow = stream.read(_FRAME)
                chunk = np.asarray(data, dtype=np.int16).reshape(-1)
                if chunk.size == 0:
                    continue
                buf = np.concatenate((buf, chunk)) if buf.size else chunk
                while buf.size >= _FRAME:
                    frame = buf[:_FRAME].copy()
                    buf = buf[_FRAME:]
                    prediction = model.predict(frame)
                    for name, scores in prediction.items():
                        score = float(max(scores.values())) if isinstance(scores, dict) else float(scores)
                        if score >= self.threshold:
                            with self._lock:
                                now = time.time()
                                if now - self._last_trigger < self.cooldown:
                                    continue
                                self._last_trigger = now
                            print(f"(wake word detectado: {name} score={score:.2f})", flush=True)
                            return name
