# application/pipeline/pipeline.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Protocol


@dataclass
class PipelineContext:
    """Contexto mutable compartido entre pasos del pipeline."""

    ruesma_xlsx: str
    secotnet_xlsx: str
    output_xlsx: str | None = None

    mapping_by_dni: Dict[str, Dict[str, float]] | None = None
    summary_rows: List[Dict[str, Any]] | None = None
    summary_csv: str | None = None

    # Objetos pesados opcionales
    workbook: Any | None = None
    worksheet_name: str | None = None


class Step(Protocol):
    def execute(self, ctx: PipelineContext) -> PipelineContext:
        raise NotImplementedError


class Pipeline:
    def __init__(self, steps: List[Step]) -> None:
        self._steps = steps

    def run(self, ctx: PipelineContext) -> PipelineContext:
        for step in self._steps:
            ctx = step.execute(ctx)
        return ctx
