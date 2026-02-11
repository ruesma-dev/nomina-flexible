# application/use_cases/process_flexible_retribucion.py
from __future__ import annotations

from dataclasses import dataclass

from application.pipeline.pipeline import Pipeline, PipelineContext
from application.pipeline.steps.apply_flexible_values import ApplyFlexibleValuesStep
from application.pipeline.steps.export_summary_csv import ExportSummaryCsvStep
from application.pipeline.steps.load_secotnet_workbook import LoadSecotnetWorkbookStep
from application.pipeline.steps.read_ruesma_flexible import ReadRuesmaFlexibleStep
from application.pipeline.steps.save_output_workbook import SaveOutputWorkbookStep
from config.settings import Settings


@dataclass
class ProcessFlexibleRetribucionUseCase:
    settings: Settings

    def execute(self, ruesma_xlsx: str, secotnet_xlsx: str) -> PipelineContext:
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)

        ctx = PipelineContext(
            ruesma_xlsx=ruesma_xlsx,
            secotnet_xlsx=secotnet_xlsx,
        )

        pipeline = Pipeline(
            steps=[
                ReadRuesmaFlexibleStep(),
                LoadSecotnetWorkbookStep(),
                ApplyFlexibleValuesStep(overwrite_existing=self.settings.overwrite_existing),
                SaveOutputWorkbookStep(
                    output_dir=self.settings.output_dir,
                    append_timestamp=self.settings.output_append_timestamp,
                ),
                ExportSummaryCsvStep(enabled=self.settings.export_summary_csv, output_dir=self.settings.output_dir),
            ]
        )

        return pipeline.run(ctx)
