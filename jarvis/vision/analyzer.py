"""Analise de imagem com OpenCV + heuristicas.

Objetivo: identificar elementos provaveis (botoes, campos, menus, janelas, anuncios)
sem depender de um modelo pesado. Heuristicas simples e seguras.
"""

from __future__ import annotations

from typing import Optional

from .models import BBox, ScreenElement, VisionAnalysis
from .ocr import extract_text
from .screen import capture_screen


def _load_cv2():
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore
        return cv2, np
    except Exception as exc:
        raise RuntimeError(
            "opencv-python-headless nao esta instalado. Instale com: pip install opencv-python-headless"
        ) from exc


def _classify_region(w: int, h: int, img_w: int, img_h: int, text: str = "") -> str:
    area = w * h
    aspect = w / max(h, 1)
    text_l = (text or "").lower()

    # anuncios: banners tipicos (largos, altura media, topo/baixo) ou texto comum
    ad_hints = ("anuncio", "ads", "advert", "sponsored", "patrocinado", "compre", "promo")
    if any(k in text_l for k in ad_hints):
        return "ad"
    if h < 120 and aspect > 4 and (y_is_banner := True):
        # banner horizontal fino
        return "ad" if area < img_w * img_h * 0.25 else "menu"

    # botao: retangulo pequeno/medio, proporcao razoavel
    if 60 <= w <= 420 and 24 <= h <= 90 and 1.5 <= aspect <= 10:
        return "button"
    # campo de entrada: retangulo mais largo e baixo
    if 120 <= w <= 900 and 20 <= h <= 60 and aspect >= 3:
        return "input"
    # menu: barra horizontal grande no topo
    if w > img_w * 0.5 and 25 <= h <= 90:
        return "menu"
    # janela/dialogo: bloco grande
    if w > img_w * 0.25 and h > img_h * 0.2:
        return "window"
    return "unknown"


def analyze_image(source, lang: str = "por+eng", max_elements: int = 40) -> list[ScreenElement]:
    """Detecta elementos visuais provaveis em uma imagem (path ou array BGR)."""
    cv2, np = _load_cv2()

    if isinstance(source, str):
        img = cv2.imread(source)
        if img is None:
            raise RuntimeError(f"Nao consegui abrir a imagem: {source}")
    else:
        img = source

    h_img, w_img = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    edged = cv2.Canny(blur, 40, 120)
    edged = cv2.dilate(edged, np.ones((3, 3), np.uint8), iterations=1)

    contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    elements: list[ScreenElement] = []

    # ordenar por area desc para priorizar grandes (janelas/menus) mas limitar
    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        area = w * h
        if area < 800 or area > (w_img * h_img * 0.9):
            continue
        if w < 30 or h < 18:
            continue
        kind = _classify_region(w, h, w_img, h_img)
        if kind == "unknown":
            continue
        conf = min(0.9, 0.35 + (area / (w_img * h_img)) * 2)
        elements.append(
            ScreenElement(
                kind=kind,
                label="",
                bbox=BBox(x=int(x), y=int(y), w=int(w), h=int(h)),
                confidence=round(conf, 3),
                source="opencv",
                meta={"area": int(area)},
            )
        )
        if len(elements) >= max_elements:
            break

    # Enriquecer com OCR: tenta rotular elementos com texto proximo
    try:
        ocr = extract_text(source if isinstance(source, str) else _bgr_to_pil(img), lang=lang)
        for el in elements:
            if not el.bbox:
                continue
            el_text = _text_inside(el.bbox, ocr.spans)
            if el_text:
                el.label = el_text.strip()[:80]
                # se texto tem dica de anuncio, marca
                low = el.label.lower()
                if any(k in low for k in ("patrocin", "sponsored", "anuncio", "advert")):
                    el.kind = "ad"
    except Exception:
        pass

    return elements


def _bgr_to_pil(img):
    from PIL import Image
    import cv2

    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def _text_inside(bbox: BBox, spans) -> str:
    parts = []
    for sp in spans:
        b = sp.bbox
        cx, cy = b.center
        if bbox.x <= cx <= bbox.x + bbox.w and bbox.y <= cy <= bbox.y + bbox.h:
            parts.append(sp.text)
    return " ".join(parts)


def analyze_screen(
    monitor: int = 1,
    region: Optional[dict] = None,
    lang: str = "por+eng",
    include_ocr: bool = True,
) -> VisionAnalysis:
    """Captura a tela e retorna uma analise completa (captura + OCR + elementos)."""
    capture = capture_screen(monitor=monitor, region=region)
    elements = []
    ocr_result = None
    try:
        elements = analyze_image(capture.path, lang=lang)
    except Exception:
        elements = []

    if include_ocr:
        try:
            ocr_result = extract_text(capture.path, lang=lang)
            # Adiciona elementos "text" grandes como labels uteis
            for sp in (ocr_result.spans or [])[:60]:
                if len(sp.text) >= 3:
                    elements.append(
                        ScreenElement(
                            kind="text",
                            label=sp.text[:80],
                            bbox=sp.bbox,
                            confidence=sp.confidence,
                            source="ocr",
                        )
                    )
        except Exception:
            ocr_result = None

    summary = _summarize(elements, ocr_result)
    return VisionAnalysis(capture=capture, ocr=ocr_result, elements=elements, summary=summary)


def _summarize(elements: list[ScreenElement], ocr_result) -> str:
    counts: dict[str, int] = {}
    for el in elements:
        counts[el.kind] = counts.get(el.kind, 0) + 1
    parts = [f"{k}={v}" for k, v in sorted(counts.items())]
    text_len = len((ocr_result.text if ocr_result else "") or "")
    base = f"elementos: {', '.join(parts) if parts else 'nenhum'}"
    if text_len:
        base += f"; texto_ocr={text_len} chars"
    return base
