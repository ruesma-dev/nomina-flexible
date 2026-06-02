# application/pipeline/steps/apply_flexible_values.py
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict

from openpyxl.worksheet.worksheet import Worksheet

from application.pipeline.pipeline import PipelineContext
from domain.errors import InvalidInputSchemaError
from domain.mapping import FlexibleMapping


def _norm_text(value: object) -> str:
    s = "" if value is None else str(value)
    s = s.strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"\s+", " ", s)
    return s


def _norm_concept_key(concept: str) -> str:
    s = concept.strip()
    while s.endswith("."):
        s = s[:-1]
    return s.strip()


@dataclass(frozen=True)
class ApplyFlexibleValuesStep:
    """
    Escribe en el Excel Secotnet los importes de retribucion flexible casando
    por DNI sobre las filas de trabajador (Tipo 'D').

    Toda la parametrizacion (que conceptos, a que columna por cabecera, cabecera
    del NIF, columna y valor del tipo de registro) viene del mapping
    (config/mapping.yaml). No hay listas hardcodeadas.
    """

    mapping: FlexibleMapping
    overwrite_existing: bool = True

    # ------------------------------------------------------------------
    # Localizacion de cabeceras (por nombre, no por posicion)
    # ------------------------------------------------------------------
    def _find_header_row(self, ws: Worksheet, max_scan_rows: int = 25) -> int:
        nif = self.mapping.nif_header
        for r in range(1, min(ws.max_row, max_scan_rows) + 1):
            for c in range(1, min(ws.max_column, 80) + 1):
                if ws.cell(row=r, column=c).value == nif:
                    return r
        raise InvalidInputSchemaError(
            f"No se ha encontrado la fila cabecera (celda '{nif}')."
        )

    def _find_col_by_header(self, ws: Worksheet, header_row: int, wanted_header: str) -> int:
        wanted = _norm_text(wanted_header)
        for c in range(1, ws.max_column + 1):
            cell_val = ws.cell(row=header_row, column=c).value
            if _norm_text(cell_val) == wanted:
                return c
        raise InvalidInputSchemaError(
            f"No se ha encontrado la columna requerida: '{wanted_header}'"
        )

    def _find_required_columns(self, ws: Worksheet, header_row: int) -> Dict[str, int]:
        """
        Localiza columnas por nombre de cabecera. La cabecera del NIF se
        identifica con key interna 'nif'; el resto, por su colkey del mapping.
        """
        cols: Dict[str, int] = {
            "nif": self._find_col_by_header(ws, header_row, self.mapping.nif_header),
        }
        for colkey, header in self.mapping.colkey_to_header.items():
            cols[colkey] = self._find_col_by_header(ws, header_row, header)
        return cols

    def _find_name_col(self, ws: Worksheet, header_row: int) -> int | None:
        """
        Localiza (opcional) la columna del nombre del trabajador por su cabecera
        (mapping.name_header). Devuelve None si no esta configurada o no existe;
        en ese caso el resumen mostrara el trabajador en blanco, sin romper.
        """
        header = (self.mapping.name_header or "").strip()
        if not header:
            return None
        wanted = _norm_text(header)
        for c in range(1, ws.max_column + 1):
            if _norm_text(ws.cell(row=header_row, column=c).value) == wanted:
                return c
        return None

    # ------------------------------------------------------------------
    def execute(self, ctx: PipelineContext) -> PipelineContext:
        if ctx.workbook is None:
            raise InvalidInputSchemaError("Workbook no cargado.")
        if not ctx.mapping_by_dni:
            ctx.summary_rows = []
            return ctx

        ws: Worksheet = ctx.workbook.active  # type: ignore[assignment]

        header_row = self._find_header_row(ws)
        cols = self._find_required_columns(ws, header_row)
        name_col = self._find_name_col(ws, header_row)
        concept_to_colkey = self.mapping.concept_to_colkey
        rt_col = self.mapping.record_type_col
        rt_val = self.mapping.record_type_value.strip().upper()

        summary_rows = []

        first_data_row = header_row + 1
        for r in range(first_data_row, ws.max_row + 1):
            record_type = ws.cell(row=r, column=rt_col).value
            if str(record_type).strip().upper() != rt_val:
                continue

            dni = ws.cell(row=r, column=cols["nif"]).value
            dni_norm = "" if dni is None else str(dni).strip().upper()
            if not dni_norm:
                continue

            per_dni = ctx.mapping_by_dni.get(dni_norm)
            if not per_dni:
                continue

            trabajador = ""
            if name_col is not None:
                nv = ws.cell(row=r, column=name_col).value
                trabajador = "" if nv is None else str(nv).strip()

            for concept_raw, amount in per_dni.items():
                concept = _norm_concept_key(concept_raw)
                colkey = concept_to_colkey.get(concept)
                if not colkey:
                    continue

                col_idx = cols[colkey]
                current_val = ws.cell(row=r, column=col_idx).value

                if (
                    current_val is not None
                    and str(current_val).strip() != ""
                    and not self.overwrite_existing
                ):
                    continue

                ws.cell(row=r, column=col_idx).value = float(amount)

                summary_rows.append(
                    {
                        "trabajador": trabajador,
                        "row": r,
                        "dni": dni_norm,
                        "concepto": concept,
                        "importe": float(amount),
                        "columna": colkey,
                    }
                )

        ctx.summary_rows = summary_rows
        return ctx
