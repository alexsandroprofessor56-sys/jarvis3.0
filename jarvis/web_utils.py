"""Utilitarios para limpeza e resumo de texto web para o Jarvis."""

from __future__ import annotations

import re


def clean_page_text(text: str) -> str:
    """Remove linhas de copyright, rodape, espacos excessivos e linhas vazias de textos web."""
    if not text:
        return ""
    lines = text.splitlines()
    cleaned_lines = []
    noise_patterns = [
        r"©",
        r"copyright",
        r"todos os direitos reservados",
        r"all rights reserved",
        r"cookie",
        r"politica de privacidade",
        r"privacy policy",
    ]
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        lower = stripped.lower()
        is_noise = any(re.search(pat, lower) for pat in noise_patterns)
        if is_noise and len(stripped) < 100:
            continue
        cleaned_lines.append(stripped)
    
    text = " ".join(cleaned_lines)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def summarize_text(text: str, max_tokens: int = 200) -> str:
    """Resume ou trunca o texto para caber no limite de tokens aproximado (aprox 4 chars/token)."""
    cleaned = clean_page_text(text)
    max_chars = max(100, max_tokens * 4)
    if len(cleaned) <= max_chars:
        return cleaned
    
    # Truncate at sentence boundary or max_chars
    truncated = cleaned[:max_chars]
    last_period = truncated.rfind(".")
    if last_period > max_chars // 2:
        truncated = truncated[:last_period + 1]
    return truncated.strip() + " [...]"
