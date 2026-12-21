"""J.A.R.V.I.S - Voice & Audio System.

Handles text-to-speech (edge-tts, Piper, espeak) and speech-to-text (Whisper).
Also includes a placeholder ElevenLabs integration that safely falls back.
"""

import sys
import os
import shutil
import subprocess
import tempfile
import asyncio
import threading
from collections import deque
from pathlib import Path

import numpy as np
import sounddevice as sd

import config


def _no_window_kwargs() -> dict:
    """Evita janela de console piscando no Windows ao chamar ffplay/powershell/etc."""
    if os.name != "nt":
        return {}
    kwargs = {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if flags:
        kwargs["creationflags"] = flags
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0
    kwargs["startupinfo"] = startupinfo
    return kwargs


# ---------- TTS (Text-to-Speech) ----------
class Speaker:
    """Voz natural em camadas: edge-tts (neural online) -> Piper (neural local) -> espeak."""

    def __init__(
        self,
        voice: str = None,
        rate: str = None,
        pitch: str = None,
        volume: str = None,
    ):
        self.voice = voice or config.TTS_VOICE
        self.rate = rate or config.TTS_RATE
        self.pitch = pitch or config.TTS_PITCH
        self.volume = volume or config.TTS_VOLUME
        self.player = self._find_player()
        self.piper_model = config.PIPER_MODEL
        self.piper_length = config.PIPER_LENGTH_SCALE
        self._proc: subprocess.Popen | None = None
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()
        proc = self._proc
        if proc is None:
            return
        try:
            proc.terminate()
        except Exception:
            pass
        try:
            proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _find_player(self):
        for player in ("mpv", "ffplay", "mpg123"):
            if shutil.which(player):
                return player
        if os.name == "nt":
            import pathlib
            local_app = pathlib.Path(os.getenv("LOCALAPPDATA", ""))
            for root in [local_app / "Microsoft" / "WinGet" / "Packages"]:
                if not root.exists():
                    continue
                for exe in root.glob("Gyan.FFmpeg_*/ffmpeg-*/bin/ffplay.exe"):
                    return str(exe)
        return None

    def _play(self, path: str) -> bool:
        if not self.player or self._stop.is_set():
            return False
        cmd = None
        player = str(self.player).lower()
        if player == "mpv":
            cmd = ["mpv", "--no-video", "--really-quiet", path]
        elif player == "ffplay" or player.endswith("ffplay.exe"):
            cmd = [self.player, "-nodisp", "-autoexit", "-loglevel", "quiet", path]
        else:
            cmd = [self.player, path]
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **_no_window_kwargs(),
            )
            while True:
                rc = self._proc.poll()
                if rc is not None:
                    return (rc == 0) and (not self._stop.is_set())
                if self._stop.wait(0.05):
                    try:
                        self._proc.terminate()
                    except Exception:
                        pass
                    try:
                        self._proc.wait(timeout=1.5)
                    except Exception:
                        try:
                            self._proc.kill()
                        except Exception:
                            pass
                    return False
        except Exception:
            return False
        finally:
            self._proc = None

    def _edge_say(self, text: str) -> bool:
        if not self.player:
            return False
        fd, path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)
        try:
            import edge_tts

            asyncio.run(
                edge_tts.Communicate(
                    text,
                    self.voice,
                    rate=self.rate,
                    volume=self.volume,
                    pitch=self.pitch,
                ).save(path)
            )
            if os.path.getsize(path) == 0:
                return False
            print("(voz: edge-tts neural)", flush=True)
            return self._play(path)
        except Exception as exc:
            print(f"(voz neural online indisponivel: {str(exc)[:100]})", flush=True)
            return False
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def _piper_say(self, text: str) -> bool:
        model = self.piper_model
        if not model or not os.path.exists(model) or not self.player:
            return False
        fd, path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            cmd = [
                sys.executable,
                "-m",
                "piper",
                "-m",
                model,
                "-f",
                path,
                "--length-scale",
                str(self.piper_length),
            ]
            r = subprocess.run(
                cmd,
                input=text,
                text=True,
                capture_output=True,
                timeout=60,
                **_no_window_kwargs(),
            )
            if r.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) == 0:
                print(f"(piper falhou: {(r.stderr or '').strip()[:120]})", flush=True)
                return False
            print("(voz: Piper neural local)", flush=True)
            return self._play(path)
        except Exception as exc:
            print(f"(piper indisponivel: {str(exc)[:100]})", flush=True)
            return False
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def _elevenlabs_say(self, text: str) -> bool:
        """Integração ElevenLabs: caso a chave ou a API falhem, retorna False para cair no fallback."""
        api_key = os.getenv('ELEVENLABS_API_KEY')
        if not api_key or not self.player:
            return False
        # A chamada real à API seria feita aqui; por segurança, retornamos False
        # para cair nos motores de fallback (edge-tts / piper).
        # Se quiser ativar, descomente a chamada HTTP abaixo:
        """
        import urllib.request, json
        headers = {'xi-api-key': api_key, 'Content-Type': 'application/json'}
        data = json.dumps({'text': text, 'model_id': 'eleven_multilingual_v2'}).encode('utf-8')
        req = urllib.request.Request('https://api.elevenlabs.io/v1/text-to-speech/EXAVITQu4vr4xnSDxMaL', data=data, headers=headers)
        res = urllib.request.urlopen(req)
        with open(tempfile.mktemp(suffix='.mp3'), 'wb') as out_f:
            out_f.write(res.read())
        return True
        """
        # Por enquanto, apenas logar e cair para o fallback:
        print("(ElevenLabs desativado/indisponivel, usando fallback...)", flush=True)
        return False

    def say(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self._stop.clear()
        print(f"Jarvis: {text}", flush=True)
        if self._elevenlabs_say(text):
            return
        if self._edge_say(text):
            return
        if self._piper_say(text):
            return
        if self._stop.is_set():
            return
        print("(voz: fallback espeak - robotica)", flush=True)
        self._tts_fallback(text)

    def _tts_fallback(self, text: str) -> None:
        for tool, cmd in (
            ("spd-say", ["spd-say", "-w", "-l", "pt-BR", text]),
            ("espeak-ng", ["espeak-ng", "-v", "pt-br", text]),
            ("espeak", ["espeak", "-v", "pt-br", text]),
        ):
            if shutil.which(tool):
                try:
                    subprocess.run(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=30,
                        **_no_window_kwargs(),
                    )
                    return
                except Exception:
                    continue

    # ---------- STT (Speech-to-Text) ----------
class Listener:
    """Local speech-to-text using faster-whisper with built-in VAD.
    Fully offline, no Google API calls. No external VAD needed.
    """

    def __init__(
        self,
        language: str = None,
        samplerate: int = 16000,
        model_size: str = None,
        device: str = None,
        compute_type: str = None,
    ):
        self.language = (language or config.LANGUAGE).split("-")[0]  # "pt-BR" -> "pt"
        self.samplerate = samplerate
        self.model_size = model_size or config.WHISPER_MODEL
        self.device = device or config.WHISPER_DEVICE
        self.compute_type = compute_type or config.WHISPER_COMPUTE_TYPE
        self._whisper = None
        self._abort = threading.Event()

    def abort(self) -> None:
        """Interrompe a captura atual (ex.: ao desligar a voz na interface)."""
        self._abort.set()

    def _get_whisper(self):
        if self._whisper is None:
            from faster_whisper import WhisperModel
            print(f"(carregando Whisper {self.model_size}...)", flush=True)
            self._whisper = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._whisper

    def record_until_silence(self) -> np.ndarray | None:
        """Escuta em streaming e grava apenas enquanto o usuario fala (VAD por energia)."""
        rate = self.samplerate
        frame = 0.03  # 30 ms por quadro
        block = max(1, int(rate * frame))
        max_blocks = int(config.MAX_RECORD_SECONDS / frame)
        silence_blocks = max(1, int(config.SILENCE_SECONDS / frame))
        preroll_blocks = max(1, int(config.PREROLL_SECONDS / frame))
        wait_blocks = max(1, int(config.WAIT_SPEECH_SECONDS / frame))
        min_samples = int(config.MIN_SPEECH_SECONDS * rate)
        base = float(config.ENERGY_THRESHOLD)

        self._abort.clear()
        preroll: deque = deque(maxlen=preroll_blocks)
        collected: list[np.ndarray] = []
        noise: list[float] = []
        floor = base
        threshold = base
        speech_started = False
        voiced_run = 0
        silent_run = 0
        waited = 0

        print("(ouvindo...)", flush=True)
        try:
            with sd.InputStream(
                samplerate=rate, channels=1, dtype="int16", blocksize=block
            ) as stream:
                for _ in range(max_blocks):
                    if self._abort.is_set():
                        return None
                    data, _overflow = stream.read(block)
                    chunk = np.asarray(data, dtype=np.int16).reshape(-1)
                    if chunk.size == 0:
                        continue
                    rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))

                    # calibracao do ruido de fundo (mediana dos primeiros quadros)
                    if len(noise) < 8:
                        noise.append(rms)
                        if len(noise) == 8:
                            median = float(np.median(noise))
                            floor = min(max(base, median), base * 3.0)
                            threshold = max(base * 1.5, min(floor * 2.5, base * 8.0))
                        preroll.append(chunk.copy())
                        continue

                    is_speech = rms > threshold

                    if not speech_started:
                        preroll.append(chunk.copy())
                        if is_speech:
                            voiced_run += 1
                            if voiced_run >= 2:
                                speech_started = True
                                collected.extend(preroll)
                                preroll.clear()
                                silent_run = 0
                        else:
                            voiced_run = 0
                            floor = 0.97 * floor + 0.03 * min(rms, base * 3.0)
                            threshold = max(base * 1.2, min(floor * 2.5, base * 8.0))
                            waited += 1
                            if waited >= wait_blocks:
                                return None  # silencio longo: devolve controle ao loop
                    else:
                        collected.append(chunk.copy())
                        if is_speech:
                            silent_run = 0
                        else:
                            silent_run += 1
                            if silent_run >= silence_blocks:
                                break
        except Exception as exc:
            print(f"(microfone indisponivel: {exc})", flush=True)
            return None

        if not speech_started:
            return None

        audio = np.concatenate(collected).astype(np.int16)
        if audio.size < min_samples:
            return None
        return audio

    def transcribe(self, audio: np.ndarray) -> str:
        """Transcribe numpy int16 array using faster-whisper with VAD filter."""
        if audio is None or len(audio) == 0:
            return ""

        audio_float = audio.astype(np.float32) / 32768.0

        try:
            model = self._get_whisper()
            kwargs = dict(language=self.language, beam_size=5, vad_filter=False)
            prompt = getattr(config, "WHISPER_PROMPT", "")
            if prompt:
                kwargs["initial_prompt"] = prompt
            segments, _ = model.transcribe(audio_float, **kwargs)
            text = " ".join(seg.text for seg in segments).strip()
            print(f"(whisper: {text!r})", flush=True)

            # Post-filter: discard likely hallucinations
            if self._is_hallucination(text):
                return ""

            return text
        except Exception as exc:
            print(f"(falha na transcri��ǜo: {exc})")
            return ""

    def _is_hallucination(self, text: str) -> bool:
        """Detect common Whisper tiny model hallucinations."""
        if not text or len(text) < 3:
            return True
        words = text.lower().split()
        if len(words) >= 4:
            unique_ratio = len(set(words)) / len(words)
            if unique_ratio < 0.4:
                return True
        hallucinations = [
            "obrigado por assistir",
            "obrigada por assistir",
            "inscreva-se no canal",
            "se inscreva no canal",
            "deixe seu like",
            "curta e compartilhe",
            "ate o proximo video",
            "legendas pela comunidade",
        ]
        for h in hallucinations:
            if h in text.lower():
                return True
        return False

    def listen(self) -> str | None:
        text, _audio = self.listen_with_audio()
        return text

    def listen_with_audio(self):
        """Retorna (texto, audio_int16) para permitir verificacao biometrica."""
        audio = self.record_until_silence()
        if audio is None:
            return None, None
        text = self.transcribe(audio)
        return text, audio