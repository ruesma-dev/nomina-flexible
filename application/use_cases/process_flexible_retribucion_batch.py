# application/use_cases/process_flexible_retribucion_batch.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from application.use_cases.process_flexible_retribucion import ProcessFlexibleRetribucionUseCase
from config.settings import Settings
from domain.errors import FlexibleRetribucionError
from infrastructure.excel.secotnet_introspection import has_workers


@dataclass(frozen=True)
class BatchItemResult:
    input_xlsx: str
    output_xlsx: Optional[str]
    summary_csv: Optional[str]
    applied_rows: int
    skipped_no_workers: bool
    error: Optional[str]


@dataclass(frozen=True)
class BatchResult:
    items: List[BatchItemResult]

    @property
    def processed_count(self) -> int:
        return sum(1 for i in self.items if (not i.skipped_no_workers) and (i.error is None))

    @property
    def skipped_count(self) -> int:
        return sum(1 for i in self.items if i.skipped_no_workers)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.items if i.error is not None)


@dataclass
class ProcessFlexibleRetribucionBatchUseCase:
    settings: Settings

    def execute(self, ruesma_xlsx: str, target_xlsx_paths: List[str]) -> BatchResult:
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)

        mapping = self.settings.mapping
        single = ProcessFlexibleRetribucionUseCase(settings=self.settings)
        items: List[BatchItemResult] = []

        for p_str in target_xlsx_paths:
            p = Path(p_str)
            try:
                if not has_workers(
                    p,
                    nif_header=mapping.nif_header,
                    record_type_col=mapping.record_type_col,
                    record_type_value=mapping.record_type_value,
                ):
                    items.append(
                        BatchItemResult(
                            input_xlsx=str(p),
                            output_xlsx=None,
                            summary_csv=None,
                            applied_rows=0,
                            skipped_no_workers=True,
                            error=None,
                        )
                    )
                    continue

                ctx = single.execute(ruesma_xlsx=ruesma_xlsx, secotnet_xlsx=str(p))
                applied_rows = len(ctx.summary_rows or [])

                items.append(
                    BatchItemResult(
                        input_xlsx=str(p),
                        output_xlsx=ctx.output_xlsx,
                        summary_csv=ctx.summary_csv,
                        applied_rows=applied_rows,
                        skipped_no_workers=False,
                        error=None,
                    )
                )

            except FlexibleRetribucionError as ex:
                items.append(
                    BatchItemResult(
                        input_xlsx=str(p),
                        output_xlsx=None,
                        summary_csv=None,
                        applied_rows=0,
                        skipped_no_workers=False,
                        error=str(ex),
                    )
                )
            except Exception as ex:  # fallback duro
                items.append(
                    BatchItemResult(
                        input_xlsx=str(p),
                        output_xlsx=None,
                        summary_csv=None,
                        applied_rows=0,
                        skipped_no_workers=False,
                        error=f"Error no controlado: {ex}",
                    )
                )

        return BatchResult(items=items)
