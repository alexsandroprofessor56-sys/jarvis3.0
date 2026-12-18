"""Captura de tela multiplataforma (mss) com fallback.

Nao depende de PyQt para captura: usa mss (rapido) e opcionalmente pyautogui.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from .models import CaptureResult


def _default_out_dir() -> Path:
    base = Path.home() / ".local" / "share" / "jarvis" / "captures"
    base.mkdir(parents=True, exist_ok=True)
    return base


def capture_screen(
    path: Optional[str] = None,
    monitor: int = 1,
    region: Optional[dict] = None,
) -> CaptureResult:
    """Captura a tela (ou uma regiao) e salva em PNG.

    monitor: 0 = todos (mss), 1 = primeiro monitor (default mss).
    region: {"left": int, "top": int, "width": int, "height": int} opcional.
    """
    try:
        import mss
        import mss.tools
    except Exception as exc:
        raise RuntimeError(
            "mss nao esta instalado. Instale com: pip install mss"
        ) from exc

    out_dir = _default_out_dir()
    ts = time.time()
    out_path = Path(path) if path else out_dir / f"capture_{int(ts * 1000)}.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with mss.mss() as sct:
        if region:
            bbox = {
                "left": int(region["left"]),
                "top": int(region["top"]),
                "width": int(region["width"]),
                "height": int(region["height"]),
            }
            shot = sct.grab(bbox)
        else:
            monitors = sct.monitors
            idx = monitor if 0 <= monitor < len(monitors) else 1
            shot = sct.grab(monitors[idx])
        mss.tools.to_png(shot.rgb, shot.size, output=str(out_path))

    return CaptureResult(
        path=str(out_path),
        width=shot.size[0],
        height=shot.size[1],
        timestamp=ts,
        monitor=monitor,
    )


def capture_to_pil(monitor: int = 1, region: Optional[dict] = None):
    """Retorna um PIL.Image da captura (util para OCR/analise sem gravar)."""
    try:
        import mss
        from PIL import Image
    except Exception as exc:
        raise RuntimeError("mss/Pillow nao instalados") from exc

    with mss.mss() as sct:
        if region:
            bbox = {
                "left": int(region["left"]),
                "top": int(region["top"]),
                "width": int(region["width"]),
                "height": int(region["height"]),
            }
            shot = sct.grab(bbox)
        else:
            monitors = sct.monitors
            idx = monitor if 0 <= monitor < len(monitors) else 1
            shot = sct.grab(monitors[idx])
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    return img


def screen_size(monitor: int = 1) -> dict:
    """Retorna tamanho do monitor (width,height)."""
    try:
        import mss
    except Exception as exc:
        raise RuntimeError("mss nao esta instalado. Instale com: pip install mss") from exc
    with mss.mss() as sct:
        monitors = sct.monitors
        idx = monitor if 0 <= monitor < len(monitors) else 1
        m = monitors[idx]
        return {"width": int(m.get("width", 0)), "height": int(m.get("height", 0)), "monitor": idx, "count": len(monitors) - 1}
