# application/pipeline/steps/export_summary_csv.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from application.pipeline.pipeline import PipelineContext


@dataclass(frozen=True)
class ExportSummaryCsvStep:
    enabled: bool
    output_dir: Path

    def execute(self, ctx: PipelineContext) -> PipelineContext:
        ctx.summary_csv = None
        if not self.enabled:
            return ctx

        rows = ctx.summary_rows or []
        if not rows:
            return ctx

        in_stem = Path(ctx.secotnet_xlsx).stem
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = (self.output_dir / f"resumen_retribucion_flexible_{in_stem}_{ts}.csv").resolve()

        df = pd.DataFrame(rows)
        df.to_csv(out_path, index=False, encoding="utf-8-sig")

        ctx.summary_csv = str(out_path)
        return ctx



