# config/settings.py
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

from domain.errors import FlexibleRetribucionError
from domain.mapping import FlexibleMapping

# Ruta por defecto del mapping.yaml: junto a este settings.py (config/).
_DEFAULT_MAPPING_PATH = Path(__file__).resolve().parent / "mapping.yaml"


def _as_bool(value: Optional[str], default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "si", "sí", "on"}


@dataclass(frozen=True)
class Settings:
    """
    Configuracion del servicio.

    NOTA sobre los dos modos de ejecucion:
      - HTTP (Azure Function): los Excels llegan por subida (bytes) y la salida
        se devuelve en memoria. NO se usan input_dir / target_dir / output_dir
        de disco; el PipelineRunner trabaja en un tempdir por invocacion.
      - CLI (main.py): modo lote sobre carpetas locales. SOLO en este modo son
        necesarias INPUT_DIR / TARGET_DIR. Por eso aqui son OPCIONALES: si
        faltan, `from_env` no falla; fallaran (con mensaje claro) unicamente al
        invocar resolve_ruesma_path / resolve_target_paths sin tenerlas.
    """

    # --- Rutas (opcionales; solo las usa el CLI por lotes) ---
    input_dir: Optional[Path]
    ruesma_file: Optional[str]
    target_dir: Optional[Path]
    target_glob: str
    output_dir: Path

    # --- Comportamiento ---
    overwrite_existing: bool
    export_summary_csv: bool
    output_append_timestamp: bool

    # --- Mapeo concepto -> columna (config/mapping.yaml) ---
    mapping: FlexibleMapping

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------
    @staticmethod
    def from_env(env_file: str | None = None) -> "Settings":
        if env_file:
            load_dotenv(env_file, override=True)
        else:
            load_dotenv(override=True)

        # Rutas: TODAS opcionales (ver nota de la clase).
        input_dir_raw = os.getenv("INPUT_DIR", "").strip()
        ruesma_file = os.getenv("RUESMA_FILE", "").strip() or None
        target_dir_raw = os.getenv("TARGET_DIR", "").strip()
        target_glob = os.getenv("TARGET_GLOB", "*.xlsx").strip() or "*.xlsx"
        output_dir = Path(os.getenv("OUTPUT_DIR", "output")).expanduser().resolve()

        overwrite_existing = _as_bool(os.getenv("OVERWRITE_EXISTING"), default=True)
        export_summary_csv = _as_bool(os.getenv("EXPORT_SUMMARY_CSV"), default=True)
        output_append_timestamp = _as_bool(
            os.getenv("OUTPUT_APPEND_TIMESTAMP"), default=False
        )

        mapping_path = os.getenv("MAPPING_PATH", "").strip()
        mapping = FlexibleMapping.from_yaml(
            Path(mapping_path).expanduser().resolve()
            if mapping_path
            else _DEFAULT_MAPPING_PATH
        )

        return Settings(
            input_dir=Path(input_dir_raw).expanduser().resolve()
            if input_dir_raw
            else None,
            ruesma_file=ruesma_file,
            target_dir=Path(target_dir_raw).expanduser().resolve()
            if target_dir_raw
            else None,
            target_glob=target_glob,
            output_dir=output_dir,
            overwrite_existing=overwrite_existing,
            export_summary_csv=export_summary_csv,
            output_append_timestamp=output_append_timestamp,
            mapping=mapping,
        )

    # ------------------------------------------------------------------
    # Resolucion de rutas (solo CLI por lotes)
    # ------------------------------------------------------------------
    def resolve_ruesma_path(self, ruesma_override: Optional[str]) -> Path:
        if ruesma_override:
            ruesma_path = Path(ruesma_override)
        elif self.input_dir and self.ruesma_file:
            ruesma_path = self.input_dir / self.ruesma_file
        else:
            raise FlexibleRetribucionError(
                "Falta el Excel Ruesma: pasa --ruesma o define INPUT_DIR + "
                "RUESMA_FILE en el .env (solo necesario en modo CLI)."
            )
        ruesma_path = ruesma_path.expanduser().resolve()
        if not ruesma_path.exists():
            raise FileNotFoundError(f"No existe el Excel Ruesma: {ruesma_path}")
        return ruesma_path

    def resolve_target_paths(
        self,
        target_dir_override: Optional[str],
        target_glob_override: Optional[str],
    ) -> List[Path]:
        if target_dir_override:
            target_dir = Path(target_dir_override).expanduser().resolve()
        elif self.target_dir:
            target_dir = self.target_dir
        else:
            raise FlexibleRetribucionError(
                "Falta la carpeta de destinos: pasa --targets-dir o define "
                "TARGET_DIR en el .env (solo necesario en modo CLI)."
            )
        if not target_dir.exists():
            raise FileNotFoundError(f"No existe TARGET_DIR: {target_dir}")

        pattern = (target_glob_override or self.target_glob).strip() or "*.xlsx"

        candidates = sorted(target_dir.glob(pattern))
        targets: List[Path] = []
        for p in candidates:
            if p.is_dir():
                continue
            if p.name.startswith("~$"):
                # temporales de Excel
                continue
            if p.suffix.lower() != ".xlsx":
                continue
            if "_RELLENO" in p.stem.upper():
                # evita re-procesar outputs si alguien los deja en destino
                continue
            targets.append(p.resolve())

        return targets
