# application/pipeline/steps/apply_flexible_values.py
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, Tuple

from openpyxl.worksheet.worksheet import Worksheet

from application.pipeline.pipeline import PipelineContext
from domain.errors import InvalidInputSchemaError


def _norm_text(value: object) -> str:
    s = "" if value is None else str(value)
    s = s.strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))  # quita tildes
    s = re.sub(r"\s+", " ", s)
    return s


def _find_header_row(ws: Worksheet, max_scan_rows: int = 25) -> int:
    for r in range(1, min(ws.max_row, max_scan_rows) + 1):
        for c in range(1, min(ws.max_column, 80) + 1):
            if ws.cell(row=r, column=c).value == "NIF":
                return r
    raise InvalidInputSchemaError("No se ha encontrado la fila cabecera (celda 'NIF').")


def _find_col_by_header(ws: Worksheet, header_row: int, wanted_header: str) -> int:
    wanted = _norm_text(wanted_header)
    for c in range(1, ws.max_column + 1):
        cell_val = ws.cell(row=header_row, column=c).value
        if _norm_text(cell_val) == wanted:
            return c
    raise InvalidInputSchemaError(f"No se ha encontrado la columna requerida: '{wanted_header}'")


def _find_required_columns(ws: Worksheet, header_row: int) -> Dict[str, int]:
    """
    Localiza columnas por nombre de cabecera (no por posición).
    """
    required_headers = {
        "nif": "NIF",
        "guarderia": "R.Flexible Guarderia",
        "restaurante": "R. Flexible T. Restaurante",
        "transporte": "R. Flexible T. Transporte",
        "especie_transporte": "Retribución Especie Transporte",  # NUEVO
        "salud": "Imp. mes seg.salud por beneficiario",
    }

    cols: Dict[str, int] = {}
    cols["nif"] = _find_col_by_header(ws, header_row, required_headers["nif"])
    cols["guarderia"] = _find_col_by_header(ws, header_row, required_headers["guarderia"])
    cols["restaurante"] = _find_col_by_header(ws, header_row, required_headers["restaurante"])
    cols["transporte"] = _find_col_by_header(ws, header_row, required_headers["transporte"])
    cols["especie_transporte"] = _find_col_by_header(ws, header_row, required_headers["especie_transporte"])
    cols["salud"] = _find_col_by_header(ws, header_row, required_headers["salud"])
    return cols


def _norm_concept_key(concept: str) -> str:
    s = concept.strip()
    while s.endswith("."):
        s = s[:-1]
    return s.strip()


@dataclass(frozen=True)
class ApplyFlexibleValuesStep:
    overwrite_existing: bool = True

    # Canonical (sin punto final) -> key interna de columna
    concept_to_colkey = {
        "2.1.4": "guarderia",
        "2.1.1": "restaurante",
        "2.1.2": "transporte",
        "2.1.3": "salud",
        "1.8.0": "especie_transporte",  # NUEVO
    }

    def execute(self, ctx: PipelineContext) -> PipelineContext:
        if ctx.workbook is None:
            raise InvalidInputSchemaError("Workbook no cargado.")
        if not ctx.mapping_by_dni:
            ctx.summary_rows = []
            return ctx

        ws: Worksheet = ctx.workbook.active  # type: ignore[assignment]

        header_row = _find_header_row(ws)
        cols = _find_required_columns(ws, header_row)

        summary_rows = []

        first_data_row = header_row + 1
        for r in range(first_data_row, ws.max_row + 1):
            record_type = ws.cell(row=r, column=1).value
            if str(record_type).strip().upper() != "D":
                continue

            dni = ws.cell(row=r, column=cols["nif"]).value
            dni_norm = "" if dni is None else str(dni).strip().upper()
            if not dni_norm:
                continue

            per_dni = ctx.mapping_by_dni.get(dni_norm)
            if not per_dni:
                continue

            # Por cada concepto aplicable encontrado para ese DNI:
            for concept_raw, amount in per_dni.items():
                concept = _norm_concept_key(concept_raw)
                colkey = self.concept_to_colkey.get(concept)
                if not colkey:
                    continue

                col_idx = cols[colkey]
                current_val = ws.cell(row=r, column=col_idx).value

                if (current_val is not None and str(current_val).strip() != "") and not self.overwrite_existing:
                    continue

                ws.cell(row=r, column=col_idx).value = float(amount)

                summary_rows.append(
                    {
                        "target_file": ctx.secotnet_xlsx,
                        "row": r,
                        "dni": dni_norm,
                        "concepto": concept,
                        "importe": float(amount),
                        "columna": colkey,
                    }
                )

        ctx.summary_rows = summary_rows
        return ctx
