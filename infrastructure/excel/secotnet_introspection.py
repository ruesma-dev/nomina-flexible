# infrastructure/excel/secotnet_introspection.py
from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from domain.errors import InvalidInputSchemaError


def has_workers(
    secotnet_xlsx: Path,
    max_scan_rows: int = 10000,
    *,
    nif_header: str = "NIF",
    record_type_col: int = 1,
    record_type_value: str = "D",
) -> bool:
    """
    Devuelve True si el Excel tiene al menos una fila de trabajador.

    Requiere localizar la cabecera (celda con `nif_header`) para empezar a
    escanear. Una fila es "de trabajador" si la columna `record_type_col`
    (1-based) vale `record_type_value` (p.ej. 'D').
    """
    wb = load_workbook(secotnet_xlsx, read_only=True, data_only=True)
    ws: Worksheet = wb.active

    header_row = _find_header_row(ws, nif_header=nif_header)
    first_data_row = header_row + 1
    last_row = min(ws.max_row, first_data_row + max_scan_rows)

    rt_val = record_type_value.strip().upper()
    for r in range(first_data_row, last_row + 1):
        record_type = ws.cell(row=r, column=record_type_col).value
        if str(record_type).strip().upper() == rt_val:
            return True
    return False


def _find_header_row(ws: Worksheet, max_scan_rows: int = 25, *, nif_header: str = "NIF") -> int:
    for r in range(1, min(ws.max_row, max_scan_rows) + 1):
        for c in range(1, min(ws.max_column, 60) + 1):
            if ws.cell(row=r, column=c).value == nif_header:
                return r
    raise InvalidInputSchemaError(
        f"No se ha encontrado la fila cabecera (celda '{nif_header}')."
    )
