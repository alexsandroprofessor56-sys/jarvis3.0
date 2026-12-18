"""Modelos Pydantic para comandos e resultados do modulo de visao."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class BBox(BaseModel):
    x: int
    y: int
    w: int
    h: int

    @property
    def center(self) -> tuple[int, int]:
        return (self.x + self.w // 2, self.y + self.h // 2)


class ScreenElement(BaseModel):
    kind: Literal["button", "input", "link", "menu", "ad", "window", "text", "unknown"] = "unknown"
    label: str = ""
    bbox: Optional[BBox] = None
    confidence: float = 0.0
    source: Literal["ocr", "opencv", "dom", "heuristic"] = "heuristic"
    meta: dict[str, Any] = Field(default_factory=dict)


class CaptureResult(BaseModel):
    path: str
    width: int
    height: int
    timestamp: float
    monitor: int = 0


class OCRSpan(BaseModel):
    text: str
    bbox: BBox
    confidence: float


class OCRResult(BaseModel):
    text: str
    spans: list[OCRSpan] = Field(default_factory=list)
    language: str = "por+eng"


class VisionAnalysis(BaseModel):
    capture: CaptureResult
    ocr: Optional[OCRResult] = None
    elements: list[ScreenElement] = Field(default_factory=list)
    summary: str = ""


class DomElement(BaseModel):
    tag: str
    text: str = ""
    selector: str = ""
    role: str = ""
    name: str = ""
    href: str = ""
    bbox: Optional[BBox] = None
    visible: bool = True
    attributes: dict[str, str] = Field(default_factory=dict)


class NavigateCommand(BaseModel):
    action: Literal[
        "open",
        "goto",
        "click",
        "type",
        "press",
        "scroll",
        "wait",
        "screenshot",
        "close",
        "back",
        "forward",
        "extract",
    ]
    target: str = ""          # url, selector, text, etc.
    value: str = ""           # texto a digitar, tecla, etc.
    tab: Optional[str] = None # nome/id da aba
    timeout_ms: int = 10000
    meta: dict[str, Any] = Field(default_factory=dict)


class NavigateResult(BaseModel):
    ok: bool
    action: str
    message: str = ""
    url: str = ""
    title: str = ""
    tab: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    screenshot: Optional[str] = None


class MemoryRecord(BaseModel):
    kind: Literal["procedure", "error", "observation", "strategy"] = "observation"
    key: str
    value: str
    success: Optional[bool] = None
    meta: dict[str, Any] = Field(default_factory=dict)


class AgentStep(BaseModel):
    step: int
    action: str
    target: str = ""
    reasoning: str = ""
    ok: bool = False
    result: str = ""


class AgentPlan(BaseModel):
    goal: str
    steps: list[AgentStep] = Field(default_factory=list)
    done: bool = False
    summary: str = ""
