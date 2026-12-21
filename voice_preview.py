#!/usr/bin/env python3
"""Pre-visualiza vozes neurais para escolher a mais natural.

Uso:
    python voice_preview.py           # gera amostras em voice_samples/
    python voice_preview.py --play    # gera e toca todas em sequencia
    python voice_preview.py --play pt-BR-ThalitaNeural

Depois de escolher, coloque o nome em JARVIS_VOICE no .env.
"""

import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path

import config

SAMPLE_TEXT = (
    "Ola Alex. Eu sou o Jarvis. Esta e uma amostra da minha voz, "
    "com pausas naturais e entonacao de conversa."
)

EDGE_VOICES = [
    "pt-BR-FranciscaNeural",
    "pt-BR-ThalitaNeural",
    "pt-BR-AntonioNeural",
]

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_samples")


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


def _find_player() -> str | None:
    for name in ("mpv", "ffplay", "mpg123"):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        # tenta ffplay instalado via WinGet (Gyan FFmpeg)
        local = Path(os.getenv("LOCALAPPDATA", ""))
        candidates = local / "Microsoft" / "WinGet" / "Packages"
        if candidates.exists():
            for exe in candidates.glob("Gyan.FFmpeg_*/ffmpeg-*/bin/ffplay.exe"):
                return str(exe)
    return None


def _play(path: str) -> None:
    player = _find_player()
    if not player:
        print("  (player de audio nao encontrado; instale ffmpeg/mpv)")
        return
    player_l = str(player).lower()
    if player_l.endswith("mpv") or player_l.endswith("mpv.exe"):
        cmd = [player, "--no-video", "--really-quiet", path]
    elif "ffplay" in player_l:
        cmd = [player, "-nodisp", "-autoexit", "-loglevel", "quiet", path]
    else:
        cmd = [player, path]
    subprocess.run(cmd, **_no_window_kwargs())


async def _edge_sample(voice: str) -> str:
    import edge_tts

    path = os.path.join(OUT_DIR, f"{voice}.mp3")
    communicate = edge_tts.Communicate(
        SAMPLE_TEXT,
        voice,
        rate=config.TTS_RATE,
        volume=config.TTS_VOLUME,
        pitch=config.TTS_PITCH,
    )
    await communicate.save(path)
    return path


def _piper_sample() -> str:
    model = str(config.PIPER_MODEL)
    if not os.path.exists(model):
        return ""
    path = os.path.join(OUT_DIR, "piper_local.wav")
    cmd = [
        sys.executable,
        "-m",
        "piper",
        "-m",
        model,
        "-f",
        path,
        "--length-scale",
        str(config.PIPER_LENGTH_SCALE),
    ]
    r = subprocess.run(cmd, input=SAMPLE_TEXT, text=True, capture_output=True, **_no_window_kwargs())
    return path if r.returncode == 0 and os.path.exists(path) else ""


def main() -> int:
    argv = sys.argv[1:]
    play = "--play" in argv
    only = [a for a in argv if a.startswith("pt-BR-") or a == "piper"]

    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Gerando amostras em {OUT_DIR} ...\n")

    generated = []
    voices = only or EDGE_VOICES
    for voice in voices:
        if voice == "piper":
            path = _piper_sample()
        else:
            try:
                path = asyncio.run(_edge_sample(voice))
            except Exception as exc:
                print(f"  {voice}: FALHA ({str(exc)[:120]})")
                continue
        if path:
            generated.append((voice, path))
            print(f"  {voice}: {path}")

    if not generated:
        print("Nenhuma amostra gerada.")
        return 1

    print(f"\nVoz atual no .env: {config.TTS_VOICE}")
    if play:
        print("Tocando amostras...\n")
        for voice, path in generated:
            print(f">> {voice}")
            _play(path)
    else:
        print("\nPara ouvir: python voice_preview.py --play")
    print("\nEscolha e edite JARVIS_VOICE no .env. Ex.: JARVIS_VOICE=pt-BR-FranciscaNeural")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
