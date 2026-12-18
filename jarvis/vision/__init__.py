"""Modulo de visao computacional e navegacao autonoma do Jarvis.

Submodulos (import lazy para nao quebrar o Jarvis se deps opcionais faltarem):
- screen: captura de tela
- ocr: reconhecimento de texto
- analyzer: deteccao de elementos visuais (OpenCV)
- dom: inteligencia DOM via Playwright
- navigator: multinavegacao / controle de abas
- memory: memoria operacional (SQLite)
- agent: agente autonomo com autocorrecao
- api: FastAPI + WebSockets para integracao em tempo real
"""

__all__ = [
    "screen",
    "ocr",
    "analyzer",
    "dom",
    "navigator",
    "memory",
    "agent",
    "api",
    "models",
]
