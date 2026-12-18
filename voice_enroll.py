"""Cadastro de voz do dono do Jarvis (biometria).

Uso:
  cd ~/jarvis
  .venv/bin/python voice_enroll.py

Grava algumas amostras da sua voz e salva os embeddings em voiceprints/.
Depois ative no .env: JARVIS_VOICE_AUTH_ENABLED=1
"""

import os
import time

import numpy as np
import sounddevice as sd

import config
from jarvis import voice_auth


SENTENCES = [
    "Jarvis, esta é a minha voz para o cadastro.",
    "Eu sou o dono deste computador e autorizo os comandos.",
    "Jarvis, confirme que você reconhece a minha voz.",
    "Abrir navegador, listar arquivos e responder no terminal.",
    "Teste de verificação biométrica de voz concluído.",
]


def record_seconds(seconds: float, samplerate: int = 16000) -> np.ndarray:
    print(f"  (gravando {seconds:.1f}s...)", flush=True)
    audio = sd.rec(
        int(seconds * samplerate),
        samplerate=samplerate,
        channels=1,
        dtype="int16",
    )
    sd.wait()
    return np.asarray(audio, dtype=np.int16).reshape(-1)


def main():
    samples_n = int(getattr(config, "VOICE_AUTH_ENROLL_SAMPLES", 3))
    seconds = float(getattr(config, "VOICE_AUTH_ENROLL_SECONDS", 4.0))
    samplerate = 16000

    print("=== Cadastro biometrico de voz do Jarvis ===")
    print(f"Diretorio: {config.VOICEPRINT_DIR}")
    print(f"Amostras: {samples_n} | Duracao: {seconds:.1f}s cada")
    print()
    if voice_auth.is_enrolled():
        ans = input("Ja existe cadastro. Substituir? (s/N): ").strip().lower()
        if ans not in ("s", "sim", "y", "yes"):
            print("Cancelado.")
            return
        voice_auth.reset()
        print("Cadastro anterior removido.")

    print()
    print("Dica: fale naturalmente, no ambiente normal de uso.")
    input("Pressione Enter para comecar...")

    saved = 0
    for i in range(samples_n):
        sentence = SENTENCES[i % len(SENTENCES)]
        print()
        print(f"Amostra {i + 1}/{samples_n}")
        print(f'Leia: "{sentence}"')
        for n in (3, 2, 1):
            print(f"  {n}...", flush=True)
            time.sleep(0.7)
        audio = record_seconds(seconds, samplerate=samplerate)
        rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))) if audio.size else 0.0
        if rms < 50:
            print("  Audio muito baixo. Tente de novo, mais perto do microfone.")
            # tenta mais uma vez
            input("  Pressione Enter para repetir esta amostra...")
            audio = record_seconds(seconds, samplerate=samplerate)
        try:
            emb = voice_auth.embed_audio(audio, sample_rate=samplerate)
            voice_auth.save_embedding(emb, name=f"owner_{i + 1:02d}.npy")
            saved += 1
            print("  Amostra salva.")
        except Exception as exc:
            print(f"  Falha ao processar amostra: {exc}")
            print("  Verifique se as dependencias estao instaladas:")
            print("  .venv/bin/pip install speechbrain torchaudio")

    print()
    if saved > 0:
        print(f"Cadastro concluido: {saved} amostra(s) salva(s).")
        print("Ative no .env:")
        print("  JARVIS_VOICE_AUTH_ENABLED=1")
        print("  JARVIS_VOICE_AUTH_THRESHOLD=0.25  (ajuste se necessario)")
    else:
        print("Nenhuma amostra salva.")


if __name__ == "__main__":
    main()
