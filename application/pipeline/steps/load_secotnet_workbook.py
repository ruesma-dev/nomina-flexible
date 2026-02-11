# application/pipeline/steps/load_secotnet_workbook.py
from __future__ import annotations

from dataclasses import dataclass

from openpyxl import load_workbook

from application.pipeline.pipeline import PipelineContext


@dataclass(frozen=True)
class LoadSecotnetWorkbookStep:
    """Carga el Excel destino (Secotnet) preservando formatos."""

    def execute(self, ctx: PipelineContext) -> PipelineContext:
        wb = load_workbook(ctx.secotnet_xlsx)
        ctx.workbook = wb
        # Usamos la hoja activa por defecto; se puede parametrizar si hiciera falta
        ctx.worksheet_name = wb.active.title
        return ctx
