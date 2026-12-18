"""Verificacao biometrica de voz (speaker verification) para o Jarvis.

Usa embeddings de locutor (ECAPA-TDNN via SpeechBrain) para confirmar
que o comando de voz veio do usuario cadastrado.

Armazenamento: arquivos .npy em JARVIS_VOICEPRINT_DIR (sem ChromaDB).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

import config

_ENCODER = None


def _voiceprint_dir() -> Path:
    return Path(
        os.path.expanduser(
            getattr(config, "VOICEPRINT_DIR", str(config.BASE_DIR / "voiceprints"))
        )
    )


def _meta_path() -> Path:
    return _voiceprint_dir() / "meta.json"


def is_enrolled() -> bool:
    d = _voiceprint_dir()
    if not d.exists():
        return False
    return any(d.glob("*.npy"))


def sample_count() -> int:
    d = _voiceprint_dir()
    if not d.exists():
        return 0
    return len(list(d.glob("*.npy")))


def reset() -> None:
    d = _voiceprint_dir()
    if not d.exists():
        return
    for p in d.glob("*.npy"):
        p.unlink()
    if _meta_path().exists():
        _meta_path().unlink()


def _get_encoder():
    """Carrega o modelo ECAPA uma vez (singleton)."""
    global _ENCODER
    if _ENCODER is not None:
        return _ENCODER

    try:
        import torch
    except Exception as exc:
        raise RuntimeError(
            "Dependencia ausente: torch. Instale com: pip install torch torchaudio speechbrain"
        ) from exc
    EncoderClassifier = None
    try:
        from speechbrain.inference.speaker import EncoderClassifier as _EC
        EncoderClassifier = _EC
    except Exception:
        try:
            from speechbrain.pretrained import EncoderClassifier as _EC
            EncoderClassifier = _EC
        except Exception as exc:
            raise RuntimeError(
                "Dependencias de biometria de voz ausentes. "
                "Instale no venv do Jarvis: pip install speechbrain torchaudio"
            ) from exc

    # Compatibilidade com versoes do SpeechBrain que exigem estrategia local.
    model_source = getattr(
        config,
        "VOICE_AUTH_MODEL",
        "speechbrain/spkrec-ecapa-voxceleb",
    )
    savedir = os.path.expanduser(
        getattr(
            config,
            "VOICE_AUTH_MODEL_DIR",
            str(Path.home() / ".cache" / "jarvis" / "spkrec-ecapa-voxceleb"),
        )
    )
    # Compatibilidade: algumas versoes aceitam local_strategy/use_auth_token, outras nao.
    attempts = []
    try:
        from speechbrain.utils.fetching import LocalStrategy
        attempts.append({"source": model_source, "savedir": savedir, "run_opts": {"device": "cpu"}, "local_strategy": LocalStrategy.COPY})
    except Exception:
        pass
    attempts.append({"source": model_source, "savedir": savedir, "run_opts": {"device": "cpu"}})
    attempts.append({"source": model_source, "savedir": savedir})
    last_exc = None
    for kwargs in attempts:
        try:
            _ENCODER = EncoderClassifier.from_hparams(**kwargs)
            print("(modelo de voz ECAPA pronto)", flush=True)
            return _ENCODER
        except TypeError as exc:
            last_exc = exc
            continue
        except Exception:
            raise
    raise RuntimeError(f"Falha ao carregar modelo de voz: {last_exc}")



def _to_audio_float(audio) -> np.ndarray:
    """Aceita int16 numpy, float32 numpy ou lista; retorna float32 mono 16k."""
    arr = np.asarray(audio)
    if arr.ndim > 1:
        arr = arr.reshape(-1)
    if np.issubdtype(arr.dtype, np.integer):
        arr = arr.astype(np.float32) / 32768.0
    else:
        arr = arr.astype(np.float32)
    # normaliza volume para estabilidade
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    if peak > 0:
        arr = arr / max(peak, 1e-6)
    return arr


def embed_audio(audio, sample_rate: int = 16000) -> np.ndarray:
    """Gera embedding 192-d do locutor a partir do audio."""
    import torch

    encoder = _get_encoder()
    wav = _to_audio_float(audio)
    if wav.size < int(sample_rate * 0.4):
        raise ValueError("Audio curto demais para verificacao de voz.")
    signal = torch.from_numpy(wav).unsqueeze(0)
    with torch.no_grad():
        emb = encoder.encode_batch(signal)
    vec = emb.squeeze().detach().cpu().numpy().astype(np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return vec


def _load_embeddings() -> list[np.ndarray]:
    d = _voiceprint_dir()
    items = []
    for p in sorted(d.glob("*.npy")):
        try:
            v = np.load(p).astype(np.float32)
            norm = float(np.linalg.norm(v))
            if norm > 0:
                v = v / norm
            items.append(v)
        except Exception:
            continue
    return items


def save_embedding(embedding: np.ndarray, name: str | None = None) -> Path:
    d = _voiceprint_dir()
    d.mkdir(parents=True, exist_ok=True)
    idx = sample_count() + 1
    fname = name or f"owner_{idx:02d}.npy"
    path = d / fname
    np.save(path, embedding.astype(np.float32))
    meta = {"samples": sample_count(), "model": getattr(config, "VOICE_AUTH_MODEL", "")}
    _meta_path().write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(d, 0o700)
        os.chmod(path, 0o600)
        os.chmod(_meta_path(), 0o600)
    except OSError:
        pass
    return path


def verify_audio(audio, sample_rate: int = 16000, threshold: float | None = None):
    """Retorna (ok, score). ok=True se a voz bate com o usuario cadastrado."""
    refs = _load_embeddings()
    if not refs:
        return False, 0.0
    if threshold is None:
        threshold = float(getattr(config, "VOICE_AUTH_THRESHOLD", 0.25))
    probe = embed_audio(audio, sample_rate=sample_rate)
    # similaridade cosseno (embeddings normalizados) -> media dos top-k
    sims = sorted((float(np.dot(probe, ref)) for ref in refs), reverse=True)
    top_k = min(5, len(sims))
    score = sum(sims[:top_k]) / top_k
    return score >= float(threshold), score


def enroll_from_audio_samples(samples: list[np.ndarray], sample_rate: int = 16000) -> int:
    """Salva embeddings de amostras ja capturadas. Retorna quantidade salva."""
    saved = 0
    for i, audio in enumerate(samples, start=1):
        emb = embed_audio(audio, sample_rate=sample_rate)
        save_embedding(emb, name=f"owner_{i:02d}.npy")
        saved += 1
    return saved
