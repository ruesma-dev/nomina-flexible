# application/pipeline/steps/read_ruesma_flexible.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable

import pandas as pd

from application.pipeline.pipeline import PipelineContext
from domain.errors import InvalidInputSchemaError
from domain.mapping import FlexibleMapping


def _norm_concept(value: object) -> str:
    """Normaliza conceptos tipo '2.1.3.' / '2.1.3' / ' 2.1.3. ' a '2.1.3'."""
    s = "" if value is None else str(value)
    s = s.strip()
    while s.endswith("."):
        s = s[:-1]
    return s.strip()


def _norm_dni(value: object) -> str:
    """Normaliza DNI/NIF: strip + upper."""
    s = "" if value is None else str(value)
    return s.strip().upper()


def _detect_columns(df: pd.DataFrame) -> tuple[object, object, object]:
    """Localiza (col_dni, col_concepto, col_importe) por nombre, tolerante."""
    cols_map = {str(c).strip().lower(): c for c in df.columns}

    dni_col = None
    for candidate in (
        "dni", "nif", "n.i.f", "documento", "doc",
        "identificacion", "identificación",
    ):
        if candidate in cols_map:
            dni_col = cols_map[candidate]
            break

    concept_col = None
    for candidate in (
        "concepto", "código concepto", "codigo concepto",
        "cod_concepto", "cod. concepto",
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
    return dni_col, concept_col, amount_col


def _accumulate_df(
    df: pd.DataFrame,
    allowed: frozenset,
    into: Dict[str, Dict[str, float]],
) -> None:
    """Suma los importes de `df` (un Excel Ruesma) dentro de `into`, in-place."""
    dni_col, concept_col, amount_col = _detect_columns(df)

    for _, row in df.iterrows():
        dni = _norm_dni(row[dni_col])
        if not dni:
            continue

        concept = _norm_concept(row[concept_col])
        if concept not in allowed:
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

        into.setdefault(dni, {})
        into[dni][concept] = into[dni].get(concept, 0.0) + amount


def read_ruesma_mapping(
    paths: Iterable,
    allowed: frozenset,
) -> Dict[str, Dict[str, float]]:
    """
    Lee uno o varios Excel Ruesma y los CONCATENA en un unico mapping:

        mapping_by_dni[dni][concepto_canonico] = suma_de_importes

    La concatenacion de varios ficheros (p.ej. empleados de varias empresas, con
    las mismas columnas y los mismos codigos) equivale a sumar las filas de
    todos ellos. Si un mismo DNI+concepto apareciera en dos ficheros, sus
    importes se suman.
    """
    combined: Dict[str, Dict[str, float]] = {}
    for p in paths:
        df = pd.read_excel(p)
        _accumulate_df(df, allowed, combined)
    return combined


@dataclass(frozen=True)
class ReadRuesmaFlexibleStep:
    """
    Paso del pipeline (modo single / CLI): lee ctx.ruesma_xlsx y construye
    ctx.mapping_by_dni. Delega en `read_ruesma_mapping` para no duplicar logica.

    En modo HTTP por lotes, el runner precalcula el mapping combinado de varios
    Excel Ruesma y lo inyecta en el contexto; en ese caso este paso no se usa.
    """

    mapping: FlexibleMapping

    def execute(self, ctx: PipelineContext) -> PipelineContext:
        ctx.mapping_by_dni = read_ruesma_mapping(
            [ctx.ruesma_xlsx], self.mapping.allowed_concepts
        )
        return ctx
