"""OCR com Tesseract (pytesseract).

Funciona em imagens (path ou PIL.Image). Se o tesseract nao estiver instalado,
retorna erro amigavel sem quebrar o Jarvis.
"""

from __future__ import annotations

import shutil
from typing import Optional

from .models import BBox, OCRResult, OCRSpan


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def _load_image(source):
    try:
        from PIL import Image
    except Exception as exc:
        raise RuntimeError("Pillow nao esta instalado. Instale com: pip install Pillow") from exc
    if isinstance(source, str):
        return Image.open(source)
    return source  # assume PIL.Image


def extract_text(source, lang: str = "por+eng") -> OCRResult:
    """Extrai texto de uma imagem. source = path ou PIL.Image."""
    if not tesseract_available():
        return OCRResult(
            text="",
            spans=[],
            language=lang,
        )

    try:
        import pytesseract
    except Exception as exc:
        raise RuntimeError(
            "pytesseract nao esta instalado. Instale com: pip install pytesseract"
        ) from exc

    img = _load_image(source)
    # Texto simples
    try:
        text = pytesseract.image_to_string(img, lang=lang) or ""
    except Exception:
        # fallback para ingles se pacote de idioma faltar
        text = pytesseract.image_to_string(img, lang="eng") or ""
        lang = "eng"

    spans: list[OCRSpan] = []
    try:
        data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
        n = len(data.get("text", []))
        for i in range(n):
            txt = (data["text"][i] or "").strip()
            if not txt:
                continue
            conf_raw = data.get("conf", ["-1"])[i]
            try:
                conf = float(conf_raw)
            except Exception:
                conf = -1.0
            if conf < 0:
                conf = 0.0
            x, y, w, h = (
                int(data["left"][i]),
                int(data["top"][i]),
                int(data["width"][i]),
                int(data["height"][i]),
            )
            spans.append(OCRSpan(text=txt, bbox=BBox(x=x, y=y, w=w, h=h), confidence=conf / 100.0))
    except Exception:
        # Se image_to_data falhar, ainda retornamos o texto bruto.
        pass

    return OCRResult(text=text.strip(), spans=spans, language=lang)


def find_text(source, query: str, lang: str = "por+eng", case_sensitive: bool = False) -> list[OCRSpan]:
    """Localiza ocorrencias de query na imagem e retorna spans com bbox."""
    result = extract_text(source, lang=lang)
    q = query if case_sensitive else query.lower()
    hits: list[OCRSpan] = []
    for span in result.spans:
        hay = span.text if case_sensitive else span.text.lower()
        if q in hay:
            hits.append(span)
    # Se nao achou por token, tenta casar no texto completo (sem bbox precisa)
    if not hits and result.text:
        hay = result.text if case_sensitive else result.text.lower()
        if q in hay:
            hits.append(OCRSpan(text=query, bbox=BBox(x=0, y=0, w=0, h=0), confidence=0.5))
    return hits
