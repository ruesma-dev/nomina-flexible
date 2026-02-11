# infrastructure/excel/secotnet_introspection.py
from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from domain.errors import InvalidInputSchemaError


def has_workers(secotnet_xlsx: Path, max_scan_rows: int = 10000) -> bool:
    """
    Devuelve True si el Excel tiene al menos una fila de trabajador (Tipo 'D').
    Requiere poder localizar la cabecera (celda 'NIF') para empezar a escanear.
    """
    wb = load_workbook(secotnet_xlsx, read_only=True, data_only=True)
    ws: Worksheet = wb.active

    header_row = _find_header_row(ws)
    first_data_row = header_row + 1
    last_row = min(ws.max_row, first_data_row + max_scan_rows)

    for r in range(first_data_row, last_row + 1):
        record_type = ws.cell(row=r, column=1).value
        if str(record_type).strip().upper() == "D":
            return True
    return False


def _find_header_row(ws: Worksheet, max_scan_rows: int = 25) -> int:
    for r in range(1, min(ws.max_row, max_scan_rows) + 1):
        for c in range(1, min(ws.max_column, 60) + 1):
            if ws.cell(row=r, column=c).value == "NIF":
                return r
    raise InvalidInputSchemaError("No se ha encontrado la fila cabecera (celda 'NIF').")
