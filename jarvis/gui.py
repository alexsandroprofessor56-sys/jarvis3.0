"""J.A.R.V.I.S - HUD Arc Core interface (PyQt6).

Interface holografica que integra o cerebro (Gemini), voz (Whisper + edge-tts),
ferramentas (terminal, arquivos, navegador, energia, sistema, criar apps) e as
regras de seguranca com confirmacao visual/por voz.
"""

import difflib
import html
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata

import config

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None

from PyQt6.QtCore import (
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QFontDatabase,
    QPainter,
    QPen,
    QRadialGradient,
    QLinearGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


STATE_COLORS = {
    "idle": QColor(0, 225, 255),
    "listening": QColor(0, 255, 190),
    "thinking": QColor(255, 184, 0),
    "speaking": QColor(120, 255, 110),
    "error": QColor(255, 80, 80),
}

STATE_LABELS = {
    "idle": "PRONTO",
    "listening": "OUVINDO...",
    "thinking": "PROCESSANDO...",
    "speaking": "FALANDO...",
    "error": "ERRO",
}


# --------------------------------------------------------------------------
# Arc Core (reactor) widget
# --------------------------------------------------------------------------
class ArcCore(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 320)
        self._state = "idle"
        self._angle = 0.0
        self._angle2 = 0.0
        self._pulse = 0.0
        self._level = 0.15
        self._spin = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_state(self, state: str):
        if state in STATE_COLORS:
            self._state = state
            self.update()

    def _tick(self):
        speed = {"idle": 0.6, "listening": 2.2, "thinking": 3.6, "speaking": 2.8}.get(
            self._state, 0.6
        )
        self._angle = (self._angle + speed) % 360
        self._angle2 = (self._angle2 - speed * 1.7) % 360
        self._spin = (self._spin + speed * 2.2) % 360
        self._pulse = (self._pulse + 0.09) % (2 * math.pi)
        target = {
            "idle": 0.16,
            "listening": 0.62,
            "thinking": 0.95,
            "speaking": 0.82,
            "error": 0.3,
        }.get(self._state, 0.16)
        self._level += (target - self._level) * 0.09
        self.update()

    def _color(self, alpha=255) -> QColor:
        c = QColor(STATE_COLORS.get(self._state, STATE_COLORS["idle"]))
        c.setAlpha(alpha)
        return c

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        R = min(w, h) / 2.0 - 10
        base = self._color()

        # rotational sweep (conic gradient)
        sweep = QConicalGradient(QPointF(cx, cy), -self._spin)
        c0 = QColor(base)
        c0.setAlpha(0)
        c1 = QColor(base)
        c1.setAlpha(45)
        sweep.setColorAt(0.0, c0)
        sweep.setColorAt(0.15, c1)
        sweep.setColorAt(0.30, c0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sweep)
        p.drawEllipse(QPointF(cx, cy), R * 0.62, R * 0.62)

        # outer ring with ticks
        pen = QPen(self._color(120))
        pen.setWidthF(1.4)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R * 0.98, R * 0.98)

        p.save()
        p.translate(cx, cy)
        for i in range(72):
            ang = math.radians(i * 5 + self._angle * 0.3)
            long_tick = (i % 6 == 0)
            r1 = R * 0.98
            r2 = R * (0.90 if long_tick else 0.945)
            a = 170 if long_tick else 80
            p.setPen(QPen(self._color(a), 1.6 if long_tick else 1.0))
            p.drawLine(
                QPointF(math.cos(ang) * r1, math.sin(ang) * r1),
                QPointF(math.cos(ang) * r2, math.sin(ang) * r2),
            )
        p.restore()

        # rotating arc ring 1
        p.save()
        p.translate(cx, cy)
        p.rotate(self._angle)
        pen = QPen(self._color(210), 3.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        rr = QRectF(-R * 0.82, -R * 0.82, R * 1.64, R * 1.64)
        for k in range(3):
            p.drawArc(rr, int((k * 120) * 16), int(58 * 16))
        p.restore()

        # rotating arc ring 2 (opposite, dashed)
        p.save()
        p.translate(cx, cy)
        p.rotate(self._angle2)
        pen = QPen(self._color(120), 1.8)
        pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        rr = QRectF(-R * 0.68, -R * 0.68, R * 1.36, R * 1.36)
        p.drawEllipse(rr)
        p.restore()

        # waveform bars around the core
        p.save()
        p.translate(cx, cy)
        n = 64
        for i in range(n):
            ang = (i / n) * 2 * math.pi + math.radians(self._angle2 * 0.6)
            phase = math.sin(self._pulse * 2 + i * 0.7) * 0.5 + 0.5
            jitter = 0.55 + 0.45 * math.sin(i * 12.9898 + self._pulse)
            amp = self._level * (0.45 + 0.55 * phase) * jitter
            r1 = R * 0.50
            r2 = r1 + R * (0.03 + 0.12 * amp)
            alpha = int(70 + 150 * amp)
            p.setPen(QPen(self._color(alpha), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(
                QPointF(math.cos(ang) * r1, math.sin(ang) * r1),
                QPointF(math.cos(ang) * r2, math.sin(ang) * r2),
            )
        p.restore()

        # core glow
        pulse_r = R * 0.42 + math.sin(self._pulse) * R * 0.02 * (0.4 + self._level)
        grad = QRadialGradient(QPointF(cx, cy), pulse_r)
        g0 = QColor(base)
        g0.setAlpha(200)
        g1 = QColor(base)
        g1.setAlpha(60)
        g2 = QColor(base)
        g2.setAlpha(0)
        grad.setColorAt(0.0, g0)
        grad.setColorAt(0.45, g1)
        grad.setColorAt(1.0, g2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(QPointF(cx, cy), pulse_r, pulse_r)

        # inner white-hot core
        core_r = R * 0.13 + math.sin(self._pulse) * R * 0.008
        core = QRadialGradient(QPointF(cx, cy), core_r)
        core.setColorAt(0.0, QColor(255, 255, 255, 255))
        core.setColorAt(0.55, self._color(235))
        core.setColorAt(1.0, self._color(0))
        p.setBrush(core)
        p.drawEllipse(QPointF(cx, cy), core_r, core_r)

        # bright inner ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self._color(220), 1.6))
        p.drawEllipse(QPointF(cx, cy), R * 0.22, R * 0.22)

        p.end()


# --------------------------------------------------------------------------
# Background grid widget (HUD floor)
# --------------------------------------------------------------------------
class HudBackground(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        # vertical fade
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(6, 12, 20))
        grad.setColorAt(1.0, QColor(2, 5, 9))
        p.fillRect(self.rect(), grad)
        # grid
        pen = QPen(QColor(20, 60, 80, 70), 1)
        p.setPen(pen)
        step = 40
        for x in range(0, w, step):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            p.drawLine(0, y, w, y)
        # soft radial glow at center-left
        glow = QRadialGradient(QPointF(w * 0.28, h * 0.45), max(w, h) * 0.55)
        glow.setColorAt(0.0, QColor(0, 180, 255, 40))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), glow)
        p.end()


# --------------------------------------------------------------------------
# Conversation worker (threaded brain + voice)
# --------------------------------------------------------------------------
# Palavra-chave configuravel (JARVIS_WAKE_WORD). Para frases, usa match por tokens.
import unicodedata
_GREETINGS = {"ei", "oi", "ola", "hey", "ok", "e", "opa"}
_WAKE_BLOCK = {"jarbas"}
_WAKE_TARGET = "jarvis"
_WAKE_PHRASE = ""

# Definição das variáveis que estavam faltando para evitar NameError
_fold = lambda phrase: unicodedata.normalize("NFKD", phrase).encode("ascii", "ignore").decode().lower().strip()
_TOKEN_RE = re.compile(r'\b\w+\b') # Padrão para encontrar tokens/ palavras na frase


def _configure_wake_word(word: str) -> None:
    global _WAKE_TARGET, _WAKE_PHRASE
    phrase = " ".join((word or "jarvis").strip().lower().split()) or "jarvis"
    _WAKE_PHRASE = phrase
    tokens = _TOKEN_RE.findall(_fold(phrase))
    _WAKE_TARGET = " ".join(tokens) if tokens else phrase


_configure_wake_word(getattr(config, "WAKE_WORD", "jarvis"))
_PAUSE_WORDS = {
    "pausa",
    "pausar",
    "pausado",
    "pause",
    "parar",
    "pare",
    "para",
    "desliga",
    "desligar",
    "desativar",
    "dormir",
    "silencio",
    "quieto",
    "cala",
    "calar",
}
_ACTIVATE_WORDS = {
    "ativar",
    "ativa",
    "ligar",
    "liga",
    "acordar",
    "voltar",
    "volta",
    "continua",
    "continuar",
}
# Frases compostas de pausa/ativacao (evitam que "pode parar" vire "sair").
_PAUSE_PHRASES = {
    "pode parar",
    "pode desligar",
    "para de falar",
    "para de ouvir",
    "para tudo",
    "parar a escuta",
    "para a escuta",
    "pausa a escuta",
    "pausar a escuta",
    "desligar a escuta",
    "desligar escuta",
    "fica quieto",
    "modo espera",
    "dorme",
    "dormir",
}
_ACTIVATE_PHRASES = {
    "pode voltar",
    "volta a ouvir",
    "voltar a ouvir",
    "volta a escutar",
    "acorda jarvis",
    "acorda",
}
_TOKEN_RE = re.compile(r"[0-9A-Za-z\u00C0-\u00FF]+")


def _fold(s: str) -> str:
    """Remove acentos preservando o comprimento (para casar indices)."""
    out = []
    for ch in s:
        d = unicodedata.normalize("NFKD", ch)
        out.append(d[0] if d else ch)
    return "".join(out).lower()


def _wake_split(text: str):
    """Separa a palavra-chave do comando. Retorna (achou, resto)."""
    text = text or ""
    for m in _TOKEN_RE.finditer(text):
        tok = _fold(m.group())
        if len(tok) < 4 or tok in _WAKE_BLOCK:
            continue
        ratio = difflib.SequenceMatcher(None, tok, _WAKE_TARGET).ratio()
        if ratio < 0.65:
            continue
        if ratio >= 0.75:
            rest = text[m.end():].lstrip(" ,.:;!?-")
            return True, rest.strip()
        before = _fold(text[: m.start()]).strip(" ,.:;!?-")
        words = [w for w in re.split(r"\s+", before) if w]
        if len(words) == 0 or (len(words) == 1 and words[0] in _GREETINGS):
            rest = text[m.end():].lstrip(" ,.:;!?-")
            return True, rest.strip()
    return False, text


def _norm_phrase(s: str) -> str:
    s = _fold(s or "").strip(" .,!?;:")
    return re.sub(r"\s+", " ", s).strip()


def _is_pause(s: str) -> bool:
    """True se a fala pede para pausar/parar de ouvir (inclusive frases compostas)."""
    t = _norm_phrase(s)
    if not t:
        return False
    if t in _PAUSE_PHRASES:
        return True
    words = t.split()
    return len(words) <= 2 and bool(words) and words[-1] in _PAUSE_WORDS


def _is_activate(s: str) -> bool:
    """True se a fala pede para voltar a ouvir."""
    t = _norm_phrase(s)
    if not t:
        return False
    if t in _ACTIVATE_PHRASES:
        return True
    words = t.split()
    return len(words) <= 2 and bool(words) and words[-1] in _ACTIVATE_WORDS


class JarvisWorker(QThread):
    message = pyqtSignal(str, str)      # role, text
    status = pyqtSignal(str)            # idle | listening | thinking | speaking | error
    confirm_request = pyqtSignal(str, int)
    sysinfo = pyqtSignal(str)
    voice_state = pyqtSignal(bool)      # listening enabled?
    activated = pyqtSignal()            # palavra-chave detectada -> ativar interface
    deactivated = pyqtSignal()          # pausado -> parar de ouvir e esconder interface
    shutdown = pyqtSignal()             # pedido explicito de encerrar o app
    log = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._inputs: "queue.Queue[str]" = queue.Queue()
        self._listening = False
        self._running = True
        self._lock = threading.Lock()
        self._pending = {}
        self._rid = 0
        self.speaker = None
        self.listener = None
        self.wake_detector = None
        self.jarvis = None
        self._awaiting_command = False
        self._awaiting_until = 0.0
        self._ui_active = False
        self._active = bool(getattr(config, "START_ACTIVE", False))
        self._last_reply = ""
        self._pause_cooldown_until = 0.0

    # --- API chamada pela GUI (main thread) ---
    def submit_text(self, text: str):
        if text and text.strip():
            self._inputs.put(text.strip())
            listener = getattr(self, "listener", None)
            speaker = getattr(self, "speaker", None)
            if speaker is not None:
                try:
                    speaker.stop()  # barge-in: interrompe fala ao receber novo comando
                except Exception:
                    pass
            if listener is not None and self._listening:
                try:
                    listener.abort()
                except Exception:
                    pass

    def set_listening(self, enabled: bool):
        with self._lock:
            self._listening = bool(enabled)
        if not self._listening:
            listener = getattr(self, "listener", None)
            if listener is not None:
                try:
                    listener.abort()
                except Exception:
                    pass
        self.voice_state.emit(self._listening)

    def set_ui_active(self, enabled: bool):
        """Interface em foco/ativa -> comandos por voz nao exigem palavra-chave."""
        with self._lock:
            self._ui_active = bool(enabled)

    def set_active(self, enabled: bool):
        """Liga/desliga a escuta de comandos (modo push-to-talk por voz)."""
        with self._lock:
            self._active = bool(enabled)

    def toggle_listening(self):
        self.set_listening(not self._listening)

    def answer_confirmation(self, rid: int, value: bool):
        with self._lock:
            item = self._pending.get(rid)
            if item:
                item["value"] = bool(value)
                item["event"].set()

    def stop(self):
        self._running = False
        try:
            if getattr(self, "listener", None):
                self.listener.abort()
        except Exception:
            pass
        try:
            if getattr(self, "speaker", None):
                self.speaker.stop()
        except Exception:
            pass

    # --- confirmacao (chamada dentro da thread -> bloqueia) ---
    def _confirm(self, question: str) -> bool:
        with self._lock:
            self._rid += 1
            rid = self._rid
            evt = threading.Event()
            self._pending[rid] = {"event": evt, "value": False}
        self.confirm_request.emit(question, rid)
        evt.wait(timeout=120)
        with self._lock:
            item = self._pending.pop(rid, {"value": False})
        return bool(item.get("value", False))

    # --- loop principal ---
    def run(self):
        try:
            from jarvis.brain import Jarvis
            from jarvis.voice import Listener, Speaker

            self.speaker = Speaker()
            self.listener = Listener()
            if config.DEDICATED_WAKE_WORD and config.WAKE_WORD_ENABLED:
                try:
                    from jarvis.wakeword import WakeWordDetector

                    detector = WakeWordDetector()
                    if detector.available():
                        detector._get_model()  # falha aqui -> fallback para STT
                        self.wake_detector = detector
                    else:
                        self.log.emit("openWakeWord indisponivel; usando wake word por STT")
                except Exception as exc:
                    self.log.emit(f"wake word dedicado indisponivel: {exc}; usando STT")
            self.jarvis = Jarvis(confirm=self._confirm)
            self._boot_done = True
        except Exception as exc:
            self.status.emit("error")
            self.message.emit("system", f"Falha ao iniciar o nucleo: {exc}")
            self.log.emit(f"init error: {exc}")
            return

        self.status.emit("idle")
        if getattr(config, "START_ACTIVE", False):
            boot = "J.A.R.V.I.S online. Pode falar ou digitar."
        elif config.WAKE_WORD_ENABLED:
            phrase = (
                "Hey Jarvis"
                if config.DEDICATED_WAKE_WORD and self.wake_detector is not None
                else config.WAKE_WORD
            )
            boot = (
                "J.A.R.V.I.S em espera. Diga "
                f"'{phrase}' para me ativar. Diga 'pausa' para parar."
            )
        else:
            boot = "J.A.R.V.I.S online. Todos os modulos carregados. Fale ou digite."
        self.message.emit("system", boot)

        start_voice = config.AUTO_LISTEN or os.getenv(
            "JARVIS_START_VOICE", ""
        ).lower() in ("1", "true", "yes", "on")
        if start_voice:
            self.set_listening(True)

        while self._running:
            # prioridade para texto digitado
            text = None
            from_voice = False
            try:
                text = self._inputs.get_nowait()
            except queue.Empty:
                text = None

            if text is None:
                with self._lock:
                    listening = self._listening
                    active = self._active
                if listening:
                    # Em espera, o wake word dedicado escuta so a palavra-chave
                    # (modelo ONNX) em vez de transcrever todo o audio com Whisper.
                    if (
                        config.DEDICATED_WAKE_WORD
                        and config.WAKE_WORD_ENABLED
                        and not active
                        and self.wake_detector is not None
                    ):
                        self.status.emit("idle")
                        detected = self.wake_detector.wait_for_wake(
                            timeout=1.0,
                            stop_check=lambda: (
                                not self._running or not self._listening
                            ),
                        )
                        if detected:
                            self._activate(speak=True)
                        continue
                    self.status.emit("listening")
                    try:
                        text, audio = self.listener.listen_with_audio()
                        from_voice = True
                    except Exception as exc:
                        self.log.emit(f"listen error: {exc}")
                        text = None
                else:
                    try:
                        text = self._inputs.get(timeout=0.2)
                    except queue.Empty:
                        continue

            if text:
                if from_voice and config.WAKE_WORD_ENABLED:
                    # O _dispatch_voice faz a biometria no ponto certo (so ao agir),
                    # e sempre permite "pausa/para" mesmo de voz nao cadastrada.
                    self._dispatch_voice(text, audio=audio)
                    continue
                # Modo sempre-ativo (sem wake word): biometria aqui, exceto pausa.
                if from_voice and not _is_pause(text) and not self._voice_authorized(audio):
                    continue
                self.message.emit("user", text)
                self._awaiting_command = False
                self._process(text)

    def _activate(self, speak: bool = True):
        with self._lock:
            self._active = True
        self._pause_cooldown_until = time.monotonic() + 4.0
        self.activated.emit()
        if speak:
            reply = "Sim, Alex? Pode falar."
            self.message.emit("jarvis", reply)
            self.status.emit("speaking")
            self.say(reply)
            self._pause_cooldown_until = time.monotonic() + 2.5
            with self._lock:
                listening = self._listening
            self.status.emit("listening" if listening else "idle")

    def _pause(self):
        with self._lock:
            self._active = False
        reply = "Pausado. Diga Jarvis quando precisar."
        self.message.emit("jarvis", reply)
        self.status.emit("speaking")
        self.say(reply)
        self.status.emit("idle")
        self.deactivated.emit()


    def _voice_authorized(self, audio) -> bool:
        """Verifica se a fala pertence ao usuario cadastrado (biometria)."""
        if audio is None:
            return True
        if not getattr(config, "VOICE_AUTH_ENABLED", False):
            return True
        try:
            from jarvis import voice_auth
        except Exception as exc:
            self.log.emit(f"voice auth unavailable: {exc}")
            return True
        if not voice_auth.is_enrolled():
            # Sem cadastro, nao bloqueia (evita travar o usuario).
            return True
        try:
            ok, score = voice_auth.verify_audio(
                audio,
                sample_rate=getattr(self.listener, "samplerate", 16000),
                threshold=getattr(config, "VOICE_AUTH_THRESHOLD", 0.25),
            )
        except Exception as exc:
            self.log.emit(f"voice auth error: {exc}")
            return True
        if ok:
            print(f"(voz verificada score={score:.3f})", flush=True)
            return True
        print(f"(voz NAO autorizada score={score:.3f})", flush=True)
        self.log.emit(f"voz rejeitada (score={score:.3f})")
        return False
    def _dispatch_voice(self, text: str, audio=None):
        # ignora eco da propria voz (evita loop de auto-resposta)
        if self._last_reply:
            ratio = difflib.SequenceMatcher(
                None, _fold(text), _fold(self._last_reply)
            ).ratio()
            if ratio > 0.72:
                print(f"(eco ignorado r={ratio:.2f})", flush=True)
                return

        found, rest = _wake_split(text)
        with self._lock:
            active = self._active
        print(
            f"(STT: {text!r} | wake={found} | ativo={active} | resto={rest!r})",
            flush=True,
        )

        if found:
            if rest and _is_pause(rest):
                # "Jarvis, pausa" explicito: respeita mesmo logo apos ativar.
                if time.monotonic() < self._pause_cooldown_until:
                    print("(pausa ignorada: cooldown apos ativacao)", flush=True)
                    return
                self._pause()
                return
            if rest and _is_activate(rest):
                if not self._voice_authorized(audio):
                    return
                self._activate()
                return
            if not rest:
                # "Jarvis" sozinho -> ativa/confirma. (Nao pausa para evitar desligar sem querer)
                if not self._voice_authorized(audio):
                    return
                if active:
                    reply = "Sim, Alex? Pode falar."
                    self.message.emit("jarvis", reply)
                    self.status.emit("speaking")
                    self.say(reply)
                    self._pause_cooldown_until = time.monotonic() + 2.5
                    with self._lock:
                        listening = self._listening
                    self.status.emit("listening" if listening else "idle")
                else:
                    self._activate()
                return
            # "Jarvis, <comando>" -> garante ativo e executa
            if not self._voice_authorized(audio):
                return
            if not active:
                self._activate(speak=False)
            self.message.emit("user", text)
            self._process(rest)
            return

        # sem a palavra-chave: so processa se estiver ativo
        if active:
            # dito sozinho ("pausa", "para", "pode parar"...): pausa de verdade,
            # mesmo sem a palavra-chave, e sem encerrar o programa.
            if _is_pause(text):
                # evita falso-positivo de STT logo apos a ativacao (o TTS/eco
                # pode ser ouvido como "para" e fechar a interface sem querer)
                if time.monotonic() < self._pause_cooldown_until:
                    print("(pausa ignorada: cooldown apos ativacao)", flush=True)
                    return
                self._pause()
                return
            if not self._voice_authorized(audio):
                return
            self.message.emit("user", text)
            self._process(text)
        else:
            print("(em espera: diga 'Jarvis' para ativar)", flush=True)

    def _process(self, text: str):
        if not text:
            return
        if config.is_exit(text):
            reply = "Ate logo, Alex. Estou aqui quando precisar."
            self.message.emit("jarvis", reply)
            self.status.emit("speaking")
            self.say(reply)
            self.set_listening(False)
            self.status.emit("idle")
            self.shutdown.emit()
            return

        self.status.emit("thinking")
        try:
            reply = self.jarvis.respond(text)
        except Exception as exc:
            self.status.emit("error")
            reply = f"Tive um problema: {exc}"
            self.message.emit("jarvis", reply)
            self.log.emit(f"respond error: {exc}")
            self.status.emit("idle")
            return

        if not reply:
            reply = "Pronto."
        self.message.emit("jarvis", reply)
        self.status.emit("speaking")
        self.say(reply)
        with self._lock:
            listening = self._listening
        self.status.emit("listening" if listening else "idle")

    def say(self, text: str):
        text = (text or "").strip()
        if text:
            self._last_reply = text
            # janela de protecao: evita o proprio TTS ser ouvido como "pausa/parar"
            self._pause_cooldown_until = time.monotonic() + max(2.0, min(5.0, len(text) * 0.04))
        try:
            if self.speaker:
                self.speaker.say(text)
        except Exception as exc:
            self.log.emit(f"tts error: {exc}")


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------
class JarvisWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("J.A.R.V.I.S")
        self.setMinimumSize(1080, 700)
        self.resize(1180, 760)

        self._really_quit = False
        self.tray = None

        self._build_ui()
        self._wire_worker()
        self._start_stats()
        self._setup_tray()

    # ---- UI ----
    def _build_ui(self):
        bg = HudBackground()
        self.setCentralWidget(bg)
        root = QHBoxLayout(bg)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(22)

        # ---------- LEFT : core ----------
        left = QVBoxLayout()
        left.setSpacing(10)

        title = QLabel("J.A.R.V.I.S")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)

        subtitle = QLabel("JUST A RATHER VERY INTELLIGENT SYSTEM")
        subtitle.setObjectName("subtitle")

        left.addWidget(title)
        left.addWidget(subtitle)

        self.core = ArcCore()
        left.addWidget(self.core, 1)

        self.status_label = QLabel("INICIALIZANDO...")
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.status_label)

        # controls
        controls = QHBoxLayout()
        controls.setSpacing(10)

        self.mic_btn = QPushButton("VOZ: OFF")
        self.mic_btn.setObjectName("micbtn")
        self.mic_btn.setCheckable(True)
        self.mic_btn.clicked.connect(self._toggle_voice)
        controls.addWidget(self.mic_btn)

        self.clear_btn = QPushButton("LIMPAR")
        self.clear_btn.setObjectName("ghostbtn")
        self.clear_btn.clicked.connect(lambda: self.chat.clear())
        controls.addWidget(self.clear_btn)

        self.reset_btn = QPushButton("REINICIAR")
        self.reset_btn.setObjectName("ghostbtn")
        self.reset_btn.clicked.connect(self._reset_chat)
        controls.addWidget(self.reset_btn)

        left.addLayout(controls)

        # stats
        self.stats = QLabel("CPU --  MEM --  DISCO --")
        self.stats.setObjectName("stats")
        self.stats.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.stats)

        left_w = QWidget()
        left_w.setLayout(left)
        left_w.setFixedWidth(430)
        root.addWidget(left_w)

        # ---------- RIGHT : chat ----------
        right = QVBoxLayout()
        right.setSpacing(12)

        head = QLabel(">> CONSOLE DE OPERACOES")
        head.setObjectName("head")
        right.addWidget(head)

        self.chat = QTextEdit()
        self.chat.setObjectName("chat")
        self.chat.setReadOnly(True)
        right.addWidget(self.chat, 1)

        input_row = QHBoxLayout()
        input_row.setSpacing(10)
        self.input = QLineEdit()
        self.input.setObjectName("input")
        self.input.setPlaceholderText("Digite um comando ou fale com o Jarvis...")
        self.input.returnPressed.connect(self._send)
        input_row.addWidget(self.input, 1)

        self.send_btn = QPushButton("ENVIAR")
        self.send_btn.setObjectName("sendbtn")
        self.send_btn.clicked.connect(self._send)
        input_row.addWidget(self.send_btn)
        right.addLayout(input_row)

        right_w = QWidget()
        right_w.setLayout(right)
        root.addWidget(right_w, 1)

        self._apply_style()
        self._add_glow(title, QColor(0, 225, 255))
        self._add_glow(self.status_label, QColor(0, 225, 255))
        self.input.setFocus()

    def _add_glow(self, widget, color):
        eff = QGraphicsDropShadowEffect(self)
        eff.setBlurRadius(24)
        eff.setColor(color)
        eff.setOffset(0, 0)
        widget.setGraphicsEffect(eff)

    def _apply_style(self):
        self.setStyleSheet(
            """
            QMainWindow { background: #03060a; }
            QLabel#title {
                color: #00e5ff;
                font-size: 34px;
                font-weight: 800;
                letter-spacing: 10px;
                font-family: 'DejaVu Sans Mono', monospace;
            }
            QLabel#subtitle {
                color: #3f7d94;
                font-size: 10px;
                letter-spacing: 4px;
                margin-bottom: 6px;
                font-family: 'DejaVu Sans Mono', monospace;
            }
            QLabel#status {
                color: #7fe9ff;
                font-size: 15px;
                font-weight: 700;
                letter-spacing: 5px;
                padding: 8px;
                font-family: 'DejaVu Sans Mono', monospace;
            }
            QLabel#head {
                color: #00e5ff;
                font-size: 12px;
                letter-spacing: 3px;
                font-family: 'DejaVu Sans Mono', monospace;
            }
            QLabel#stats {
                color: #39b0c9;
                font-size: 11px;
                letter-spacing: 2px;
                padding-top: 4px;
                font-family: 'DejaVu Sans Mono', monospace;
            }
            QTextEdit#chat {
                background: rgba(4, 10, 16, 200);
                border: 1px solid #0d3946;
                border-radius: 10px;
                color: #cfe8ff;
                font-family: 'DejaVu Sans Mono', monospace;
                font-size: 13px;
                padding: 12px;
                selection-background-color: #0a5566;
            }
            QLineEdit#input {
                background: rgba(4, 12, 18, 220);
                border: 1px solid #0d5566;
                border-radius: 8px;
                color: #dff6ff;
                font-family: 'DejaVu Sans Mono', monospace;
                font-size: 14px;
                padding: 11px 14px;
            }
            QLineEdit#input:focus { border: 1px solid #00e5ff; }
            QPushButton {
                font-family: 'DejaVu Sans Mono', monospace;
                font-size: 12px;
                letter-spacing: 2px;
                border-radius: 8px;
                padding: 10px 16px;
                font-weight: 700;
            }
            QPushButton#sendbtn {
                background: #00242e;
                color: #00e5ff;
                border: 1px solid #00a9c4;
            }
            QPushButton#sendbtn:hover { background: #00394a; }
            QPushButton#micbtn {
                background: #001b1f;
                color: #6fd7e6;
                border: 1px solid #0d5566;
            }
            QPushButton#micbtn:checked {
                background: #003b2f;
                color: #6bffbf;
                border: 1px solid #12ffa0;
            }
            QPushButton#ghostbtn {
                background: transparent;
                color: #4a9db0;
                border: 1px solid #123a44;
            }
            QPushButton#ghostbtn:hover { color: #8fe9ff; border: 1px solid #1d6b7a; }
            """
        )

    # ---- worker ----
    def _wire_worker(self):
        self.worker = JarvisWorker()
        self.worker.message.connect(self._on_message)
        self.worker.status.connect(self._on_status)
        self.worker.confirm_request.connect(self._on_confirm_request)
        self.worker.voice_state.connect(self._on_voice_state)
        self.worker.activated.connect(self._on_activated)
        self.worker.deactivated.connect(self._on_deactivated)
        self.worker.shutdown.connect(self._quit)
        self.worker.log.connect(self._on_log)
        self.worker.start()

    # ---- tray / ativacao em segundo plano ----
    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("J.A.R.V.I.S - diga 'Jarvis' para ativar")
        menu = QMenu()
        act_open = menu.addAction("Ativar (ouvir)")
        act_open.triggered.connect(self._tray_activate)
        act_pause = menu.addAction("Pausar (parar de ouvir)")
        act_pause.triggered.connect(self._tray_pause)
        menu.addSeparator()
        act_quit = menu.addAction("Sair de vez")
        act_quit.triggered.connect(self._quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._tray_activate()

    def _tray_activate(self):
        try:
            self.worker.set_active(True)
        except Exception:
            pass
        self._show_front()

    def _tray_pause(self):
        try:
            self.worker.set_active(False)
        except Exception:
            pass
        self.hide()
        if self.tray:
            try:
                self.tray.showMessage(
                    "J.A.R.V.I.S",
                    "Pausado. Diga 'Jarvis' para me ativar.",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
            except Exception:
                pass

    def _show_front(self):
        """Traz a interface para frente, mesmo minimizada ou em outra area de trabalho."""
        try:
            if self.isMinimized():
                self.showNormal()
            self.show()
        except Exception:
            pass
        # nativo primeiro (evita o timestamp de foco "velho" do Qt bloquear o WM)
        self._force_front_native()
        try:
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
            self.raise_()
            self.activateWindow()
            self.input.setFocus()
            self.core.set_state("listening")
        except Exception:
            pass
        # No Windows, um segundo passe apos o evento ajuda a trazer a janela
        QTimer.singleShot(120, self._force_front_native)
        try:
            self.worker.set_ui_active(True)
        except Exception:
            pass

    def _force_front_native(self):
        """Reforca via wmctrl/xdotool (contorna o bloqueio de foco do WM)."""
        title = "J.A.R.V.I.S"
        xdotool = shutil.which("xdotool")
        wmctrl = shutil.which("wmctrl")
        if not xdotool and not wmctrl:
            # Windows/macOS (ou Linux sem wmctrl/xdotool): usa Qt nativo.
            try:
                if sys.platform == "win32":
                    import ctypes
                    hwnd = int(self.winId())
                    user32 = ctypes.windll.user32
                    SW_RESTORE = 9
                    user32.ShowWindow(hwnd, SW_RESTORE)
                    user32.SetForegroundWindow(hwnd)
                self.raise_()
                self.activateWindow()
            except Exception:
                pass
            return
        ids = []
        try:
            if xdotool:
                # a janela pode ter acabado de ser criada (startup escondido): tenta algumas vezes
                for _ in range(10):
                    ids = subprocess.run(
                        [xdotool, "search", "--name", title],
                        capture_output=True,
                        text=True,
                        timeout=3,
                    ).stdout.split()
                    if ids:
                        break
                    QApplication.processEvents()
                    time.sleep(0.08)
            print(
                f"(front: ids={ids} xdotool={bool(xdotool)} wmctrl={bool(wmctrl)})",
                flush=True,
            )
            if ids:
                if wmctrl:
                    subprocess.run(
                        [wmctrl, "-i", "-r", ids[0], "-b", "remove,hidden"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
                    subprocess.run(
                        [wmctrl, "-i", "-a", ids[0]],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
                if xdotool:
                    subprocess.run(
                        [xdotool, "windowmap", ids[0]],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
                    subprocess.run(
                        [xdotool, "windowraise", ids[0]],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
                    subprocess.run(
                        [xdotool, "windowactivate", ids[0]],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3,
                    )
            elif wmctrl:
                subprocess.run(
                    [wmctrl, "-a", title],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            print("(front: ok)", flush=True)
        except Exception as exc:
            print(f"(front erro: {exc})", flush=True)

    def _on_activated(self):
        """Palavra-chave ouvida: traz a interface para frente (mesmo em segundo plano)."""
        self._show_front()

    def _on_deactivated(self):
        """Pausado: para de processar e esconde a interface (fica na bandeja)."""
        try:
            self.worker.set_ui_active(False)
        except Exception:
            pass
        self.hide()
        if self.tray:
            try:
                self.tray.showMessage(
                    "J.A.R.V.I.S",
                    "Em espera. Diga 'Jarvis' para me ativar.",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
            except Exception:
                pass

    def _quit(self):
        self._really_quit = True
        try:
            self.worker.stop()
            self.worker.set_listening(False)
            self.worker.wait(2500)
        except Exception:
            pass
        try:
            if self.tray:
                self.tray.hide()
        except Exception:
            pass
        app = QApplication.instance()
        if app:
            app.quit()
        self.close()

    # ---- stats ----
    def _start_stats(self):
        self._stats_timer = QTimer(self)
        self._stats_timer.timeout.connect(self._update_stats)
        self._stats_timer.start(1000)
        self._update_stats()

    def _update_stats(self):
        clock = time.strftime("%H:%M:%S")
        if psutil is not None:
            try:
                cpu = psutil.cpu_percent(interval=None)
                mem = psutil.virtual_memory().percent
                disk_root = os.path.abspath(os.sep)
                if os.name == "nt":
                    disk_root = os.environ.get("SystemDrive", "C:") + "\\"
                du = psutil.disk_usage(disk_root)
                self.stats.setText(
                    f"CPU {cpu:3.0f}%   MEM {mem:3.0f}%   DISCO {du.percent:3.0f}%   {clock}"
                )
                return
            except Exception:
                pass
        self.stats.setText(f"{clock}")

    # ---- actions ----
    def _send(self):
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.worker.submit_text(text)

    def _toggle_voice(self):
        on = self.mic_btn.isChecked()
        self.worker.set_listening(on)

    def _reset_chat(self):
        try:
            if self.worker.jarvis:
                self.worker.jarvis.reset()
        except Exception:
            pass
        self._on_message("system", "Contexto reiniciado. Nova sessao pronta.")

    def _on_voice_state(self, on: bool):
        self.mic_btn.setChecked(on)
        self.mic_btn.setText("VOZ: ON" if on else "VOZ: OFF")
        if on:
            self._on_message("system", "Microfone ativado. Fale com o Jarvis.")

    # ---- signals from worker ----
    def _on_status(self, state: str):
        self.core.set_state(state)
        self.status_label.setText(STATE_LABELS.get(state, state.upper()))
        color = STATE_COLORS.get(state, STATE_COLORS["idle"])
        self.status_label.setStyleSheet(
            f"color: {color.name()}; font-size: 15px; font-weight: 700; "
            "letter-spacing: 5px; padding: 8px; font-family: 'DejaVu Sans Mono', monospace;"
        )

    def _on_message(self, role: str, text: str):
        safe = html.escape(text).replace("\n", "<br>")
        if role == "user":
            prefix = "<span style='color:#7fd6ff;'>ALEX &gt;</span> "
            body = f"<span style='color:#dff6ff;'>{safe}</span>"
        elif role == "jarvis":
            prefix = "<span style='color:#00e5ff;'>J.A.R.V.I.S &gt;</span> "
            body = f"<span style='color:#bfefff;'>{safe}</span>"
        else:
            prefix = "<span style='color:#ffb800;'>SISTEMA &gt;</span> "
            body = f"<span style='color:#e7c98a;'>{safe}</span>"
        self.chat.append(f"{prefix}{body}")
        self.chat.append("")
        bar = self.chat.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _on_confirm_request(self, question: str, rid: int):
        box = QMessageBox(self)
        box.setWindowTitle("Confirmacao de seguranca")
        box.setText(question)
        box.setInformativeText("Esta acao pode ser destrutiva. Autorizar?")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.setStyleSheet(
            "QMessageBox { background:#071018; } QLabel { color:#dff6ff; "
            "font-family:'DejaVu Sans Mono'; } QPushButton { color:#00e5ff; "
            "background:#00242e; border:1px solid #00a9c4; padding:8px 16px; "
            "border-radius:6px; font-family:'DejaVu Sans Mono'; }"
        )
        result = box.exec()
        self.worker.answer_confirmation(
            rid, result == QMessageBox.StandardButton.Yes
        )

    def _on_log(self, text: str):
        self._on_message("system", text)

    def _sync_ui_active(self):
        active = bool(
            self.isActiveWindow() and self.isVisible() and not self.isMinimized()
        )
        worker = getattr(self, "worker", None)
        if worker is not None:
            try:
                worker.set_ui_active(active)
            except Exception:
                pass
        return active

    def changeEvent(self, event):  # noqa: N802
        et = event.type()
        if et == QEvent.Type.ActivationChange:
            if self._sync_ui_active() and self.isActiveWindow():
                self.input.setFocus()
        elif et == QEvent.Type.WindowStateChange:
            self._sync_ui_active()
        super().changeEvent(event)

    def closeEvent(self, event):  # noqa: N802
        if not self._really_quit:
            event.ignore()
            self.hide()
            try:
                self.worker.set_ui_active(False)
            except Exception:
                pass
            if self.tray:
                try:
                    self.tray.showMessage(
                        "J.A.R.V.I.S",
                        "Continuo em segundo plano. Diga 'Jarvis' para eu voltar.",
                        QSystemTrayIcon.MessageIcon.Information,
                        3500,
                    )
                except Exception:
                    pass
            return
        try:
            self.worker.stop()
            self.worker.set_listening(False)
            self.worker.wait(2500)
        except Exception:
            pass
        event.accept()


def _acquire_gui_single_instance(name: str = "Local\\JarvisGuiMutex") -> bool:
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, name)
        _acquire_gui_single_instance._handle = handle  # type: ignore[attr-defined]
        err = ctypes.get_last_error()
        if not handle:
            return True
        return err != 183
    except Exception:
        return True


def main(argv=None):
    argv = list(argv or [])
    if not _acquire_gui_single_instance():
        print("Outra instancia do Jarvis GUI ja esta rodando. Saindo.")
        return 0
    app = QApplication(argv)
    app.setQuitOnLastWindowClosed(False)
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSize(11)
    app.setFont(font)
    win = JarvisWindow()
    shot = os.getenv("JARVIS_SCREENSHOT")
    if getattr(config, "START_ACTIVE", False) or shot:
        win.show()
    else:
        win.hide()
        if win.tray:
            try:
                win.tray.showMessage(
                    "J.A.R.V.I.S",
                    "Em espera. Diga 'Jarvis' para me ativar.",
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            except Exception:
                pass
    if shot:
        def _grab():
            try:
                pix = win.grab()
                pix.save(shot)
                print(f"(screenshot salvo em {shot})", flush=True)
            except Exception as exc:
                print(f"(falha screenshot: {exc})", flush=True)
        QTimer.singleShot(int(os.getenv("JARVIS_SCREENSHOT_DELAY", "2500")), _grab)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())







