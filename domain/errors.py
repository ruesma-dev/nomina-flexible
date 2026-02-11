# domain/errors.py
from __future__ import annotations


class FlexibleRetribucionError(Exception):
    """Error base del dominio."""


class InvalidInputSchemaError(FlexibleRetribucionError):
    """Los Excel de entrada no tienen el esquema esperado."""


class ProcessingError(FlexibleRetribucionError):
    """Error durante el procesamiento."""
