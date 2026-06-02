# application/use_cases/process_flexible_retribucion.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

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

    def execute(
        self,
        ruesma_xlsx: str,
        secotnet_xlsx: str,
        mapping_by_dni: Optional[Dict[str, Dict[str, float]]] = None,
    ) -> PipelineContext:
        """
        Procesa UN Secotnet.

        - Si `mapping_by_dni` es None (modo single / CLI): el pipeline incluye el
          paso de lectura, que lee `ruesma_xlsx`.
        - Si `mapping_by_dni` viene dado (modo HTTP por lotes): se inyecta en el
          contexto y se OMITE el paso de lectura. Asi el runner puede leer y
          concatenar varios Excel Ruesma UNA sola vez y reutilizar el resultado
          para todos los Secotnet.
        """
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)

        mapping = self.settings.mapping

        ctx = PipelineContext(
            ruesma_xlsx=ruesma_xlsx,
            secotnet_xlsx=secotnet_xlsx,
        )

        steps = []
        if mapping_by_dni is None:
            steps.append(ReadRuesmaFlexibleStep(mapping=mapping))
        else:
            ctx.mapping_by_dni = mapping_by_dni

        steps.extend([
            LoadSecotnetWorkbookStep(),
            ApplyFlexibleValuesStep(
                mapping=mapping,
                overwrite_existing=self.settings.overwrite_existing,
            ),
            SaveOutputWorkbookStep(
                output_dir=self.settings.output_dir,
                append_timestamp=self.settings.output_append_timestamp,
            ),
            ExportSummaryCsvStep(
                enabled=self.settings.export_summary_csv,
                output_dir=self.settings.output_dir,
            ),
        ])

        pipeline = Pipeline(steps=steps)
        return pipeline.run(ctx)
