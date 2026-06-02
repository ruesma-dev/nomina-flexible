# domain/mapping.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict

import yaml

from domain.errors import InvalidInputSchemaError


def _norm_concept(value: object) -> str:
    """Normaliza '2.1.3.' / '2.1.3' / ' 2.1.3. ' -> '2.1.3'."""
    s = "" if value is None else str(value)
    s = s.strip()
    while s.endswith("."):
        s = s[:-1]
    return s.strip()


@dataclass(frozen=True)
class ConceptColumn:
    """Un concepto Ruesma y la columna del Secotnet donde se vuelca."""

    concept: str          # canonico, sin punto final (p.ej. "2.1.1")
    colkey: str           # identificador interno de columna
    header: str           # cabecera EXACTA en el Excel Secotnet


@dataclass(frozen=True)
class FlexibleMapping:
    """
    Mapeo completo Retribucion Flexible, cargado desde config/mapping.yaml.

    Es la fuente UNICA de verdad: tanto el paso de lectura (que conceptos se
    admiten) como el de escritura (concepto -> columna por cabecera) parten
    de este objeto.
    """

    columns: tuple[ConceptColumn, ...]
    nif_header: str = "NIF"
    record_type_col: int = 1
    record_type_value: str = "D"
    name_header: str = ""

    # ------------------------------------------------------------------
    # Vistas derivadas (lo que consumen los pasos del pipeline)
    # ------------------------------------------------------------------
    @property
    def allowed_concepts(self) -> frozenset[str]:
        """Conceptos canonicos admitidos (para el paso de lectura)."""
        return frozenset(c.concept for c in self.columns)

    @property
    def concept_to_colkey(self) -> Dict[str, str]:
        """concepto canonico -> colkey interno."""
        return {c.concept: c.colkey for c in self.columns}

    @property
    def colkey_to_header(self) -> Dict[str, str]:
        """colkey interno -> cabecera exacta en el Secotnet."""
        return {c.colkey: c.header for c in self.columns}

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------
    @classmethod
    def from_yaml(cls, yaml_path: Path) -> "FlexibleMapping":
        if not yaml_path.exists():
            raise InvalidInputSchemaError(
                f"No existe el fichero de mapeo: {yaml_path}"
            )
        with yaml_path.open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}

        conceptos = raw.get("conceptos") or {}
        if not conceptos:
            raise InvalidInputSchemaError(
                "El mapping.yaml no contiene la seccion 'conceptos'."
            )

        columns: list[ConceptColumn] = []
        for code, spec in conceptos.items():
            spec = spec or {}
            colkey = str(spec.get("colkey", "")).strip()
            header = str(spec.get("header", "")).strip()
            if not colkey or not header:
                raise InvalidInputSchemaError(
                    f"Concepto '{code}' en mapping.yaml necesita 'colkey' y 'header'."
                )
            columns.append(
                ConceptColumn(
                    concept=_norm_concept(code),
                    colkey=colkey,
                    header=header,
                )
            )

        return cls(
            columns=tuple(columns),
            nif_header=str(raw.get("nif_header", "NIF")).strip() or "NIF",
            record_type_col=int(raw.get("record_type_col", 1)),
            record_type_value=str(raw.get("record_type_value", "D")).strip() or "D",
            name_header=str(raw.get("name_header", "")).strip(),
        )
