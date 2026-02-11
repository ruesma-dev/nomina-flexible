# application/pipeline/steps/save_output_workbook.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from application.pipeline.pipeline import PipelineContext
from domain.errors import InvalidInputSchemaError


@dataclass(frozen=True)
class SaveOutputWorkbookStep:
    output_dir: Path
    append_timestamp: bool = False

    def execute(self, ctx: PipelineContext) -> PipelineContext:
        if ctx.workbook is None:
            raise InvalidInputSchemaError("Workbook no cargado.")

        in_path = Path(ctx.secotnet_xlsx)
        suffix = in_path.suffix or ".xlsx"

        if self.append_timestamp:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_name = f"{in_path.stem}_RELLENO_{ts}{suffix}"
        else:
            out_name = f"{in_path.stem}_RELLENO{suffix}"

        out_path = (self.output_dir / out_name).resolve()
        ctx.workbook.save(out_path)  # type: ignore[union-attr]
        ctx.output_xlsx = str(out_path)
        return ctx
