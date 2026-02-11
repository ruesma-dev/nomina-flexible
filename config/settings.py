# config/settings.py
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from dotenv import load_dotenv


def _as_bool(value: Optional[str], default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "si", "sí"}


@dataclass(frozen=True)
class Settings:
    input_dir: Path
    ruesma_file: str

    target_dir: Path
    target_glob: str

    output_dir: Path
    overwrite_existing: bool
    export_summary_csv: bool
    output_append_timestamp: bool

    @staticmethod
    def from_env(env_file: str | None = None) -> "Settings":
        if env_file:
            load_dotenv(env_file, override=True)
        else:
            load_dotenv(override=True)

        input_dir_raw = os.getenv("INPUT_DIR", "").strip()
        if not input_dir_raw:
            raise ValueError("Falta INPUT_DIR en el .env")

        ruesma_file = os.getenv("RUESMA_FILE", "").strip()
        if not ruesma_file:
            raise ValueError("Falta RUESMA_FILE en el .env")

        target_dir_raw = os.getenv("TARGET_DIR", "").strip()
        if not target_dir_raw:
            raise ValueError("Falta TARGET_DIR en el .env")

        target_glob = os.getenv("TARGET_GLOB", "*.xlsx").strip() or "*.xlsx"

        output_dir = Path(os.getenv("OUTPUT_DIR", "out")).expanduser().resolve()

        overwrite_existing = _as_bool(os.getenv("OVERWRITE_EXISTING"), default=True)
        export_summary_csv = _as_bool(os.getenv("EXPORT_SUMMARY_CSV"), default=True)
        output_append_timestamp = _as_bool(os.getenv("OUTPUT_APPEND_TIMESTAMP"), default=False)

        return Settings(
            input_dir=Path(input_dir_raw).expanduser().resolve(),
            ruesma_file=ruesma_file,
            target_dir=Path(target_dir_raw).expanduser().resolve(),
            target_glob=target_glob,
            output_dir=output_dir,
            overwrite_existing=overwrite_existing,
            export_summary_csv=export_summary_csv,
            output_append_timestamp=output_append_timestamp,
        )

    def resolve_ruesma_path(self, ruesma_override: Optional[str]) -> Path:
        ruesma_path = Path(ruesma_override) if ruesma_override else (self.input_dir / self.ruesma_file)
        ruesma_path = ruesma_path.expanduser().resolve()
        if not ruesma_path.exists():
            raise FileNotFoundError(f"No existe el Excel Ruesma: {ruesma_path}")
        return ruesma_path

    def resolve_target_paths(
        self,
        target_dir_override: Optional[str],
        target_glob_override: Optional[str],
    ) -> List[Path]:
        target_dir = Path(target_dir_override).expanduser().resolve() if target_dir_override else self.target_dir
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
                # evita re-procesar outputs si alguien los deja en la carpeta destino
                continue
            targets.append(p.resolve())

        return targets
