# application/pipeline/steps/read_ruesma_flexible.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import pandas as pd

from application.pipeline.pipeline import PipelineContext
from domain.errors import InvalidInputSchemaError


def _norm_concept(value: object) -> str:
    """
    Normaliza conceptos tipo '2.1.3.' / '2.1.3' / ' 2.1.3. ' a '2.1.3'
    """
    s = "" if value is None else str(value)
    s = s.strip()
    while s.endswith("."):
        s = s[:-1]
    return s.strip()


def _norm_dni(value: object) -> str:
    """
    Normaliza DNI/NIF: strip + upper.
    """
    s = "" if value is None else str(value)
    return s.strip().upper()


@dataclass(frozen=True)
class ReadRuesmaFlexibleStep:
    """
    Lee el Excel de Ruesma y construye:
    ctx.mapping_by_dni[dni][concept_code] = suma_importe

    Se omite expresamente el concepto 2.1.3.
    """

    _allowed_concepts = {
        "2.1.1",  # Restaurante
        "2.1.2",  # Transporte
        "2.1.4",  # Guardería
        "1.8.0",  # Retribución Especie Transporte
    }

    def execute(self, ctx: PipelineContext) -> PipelineContext:
        df = pd.read_excel(ctx.ruesma_xlsx)

        # Normaliza nombres de columnas
        cols_map = {str(c).strip().lower(): c for c in df.columns}

        dni_col = None
        for candidate in (
            "dni",
            "nif",
            "n.i.f",
            "documento",
            "doc",
            "identificacion",
            "identificación",
        ):
            if candidate in cols_map:
                dni_col = cols_map[candidate]
                break

        concept_col = None
        for candidate in (
            "concepto",
            "código concepto",
            "codigo concepto",
            "cod_concepto",
            "cod. concepto",
        ):
            if candidate in cols_map:
                concept_col = cols_map[candidate]
                break

        amount_col = None
        for candidate in ("importe", "importe €", "importe eur", "valor", "cantidad", "imp"):
            if candidate in cols_map:
                amount_col = cols_map[candidate]
                break

        if dni_col is None or concept_col is None or amount_col is None:
            raise InvalidInputSchemaError(
                "No se han encontrado columnas necesarias en el Excel Ruesma "
                "(DNI/NIF, Concepto, Importe)."
            )

        mapping_by_dni: Dict[str, Dict[str, float]] = {}

        for _, row in df.iterrows():
            dni = _norm_dni(row[dni_col])
            if not dni:
                continue

            concept = _norm_concept(row[concept_col])
            if concept not in self._allowed_concepts:
                continue

            raw_amount = row[amount_col]
            if raw_amount is None or (isinstance(raw_amount, float) and pd.isna(raw_amount)):
                continue

            try:
                amount = float(raw_amount)
            except (TypeError, ValueError):
                continue

            if amount == 0:
                continue

            mapping_by_dni.setdefault(dni, {})
            mapping_by_dni[dni][concept] = mapping_by_dni[dni].get(concept, 0.0) + amount

        ctx.mapping_by_dni = mapping_by_dni
        return ctx