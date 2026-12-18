#!/usr/bin/env python3
"""Pre-visualiza vozes neurais para escolher a mais natural.

Uso:
    .venv/bin/python voice_preview.py           # gera amostras em voice_samples/
    .venv/bin/python voice_preview.py --play    # gera e toca todas em sequencia
    .venv/bin/python voice_preview.py --play pt-BR-ThalitaNeural

Depois de escolher, coloque o nome em JARVIS_VOICE no .env.
"""

import asyncio
import os
import shutil
import subprocess
import sys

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


def _play(path: str) -> None:
    player = shutil.which("mpv") or shutil.which("ffplay")
    if not player:
        return
    if player.endswith("mpv"):
        subprocess.run(["mpv", "--no-video", "--really-quiet", path])
    else:
        subprocess.run(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path])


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
    model = config.PIPER_MODEL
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
    r = subprocess.run(cmd, input=SAMPLE_TEXT, text=True, capture_output=True)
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
                print(f"  {voice}: FALHA ({str(exc)[:60]})")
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
        print("\nPara ouvir: .venv/bin/python voice_preview.py --play")
    print("\nEscolha e edite JARVIS_VOICE no .env. Ex.: JARVIS_VOICE=pt-BR-FranciscaNeural")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
