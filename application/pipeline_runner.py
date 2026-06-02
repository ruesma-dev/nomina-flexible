# application/pipeline_runner.py
"""
Adaptador del pipeline para invocacion HTTP (Azure Function).

A diferencia de `main.py` (CLI por carpetas), este runner:
  - Acepta UNO O VARIOS Excel Ruesma y N Excel Secotnet como BYTES (multipart).
  - Lee y CONCATENA todos los Ruesma en un unico mapping_by_dni UNA sola vez
    (empleados de varias empresas con las mismas columnas y codigos -> se suman
    por DNI/concepto) y reutiliza ese mapping para todos los Secotnet.
  - Usa un directorio temporal por invocacion (aislamiento entre llamadas).
  - Reutiliza EXACTAMENTE el mismo use case single que usa el CLI.
  - Devuelve en memoria: tabla resumen, tabla por fichero, los xlsx rellenados
    como bytes (base64) y un CSV resumen combinado opcional.
  - NO persiste nada fuera del tempdir; al salir se borra.
"""
from __future__ import annotations

import io
import logging
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from application.pipeline.steps.read_ruesma_flexible import read_ruesma_mapping
from application.use_cases.process_flexible_retribucion import (
    ProcessFlexibleRetribucionUseCase,
)
from config.settings import Settings
from domain.errors import FlexibleRetribucionError
from infrastructure.excel.secotnet_introspection import has_workers

log = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Data containers
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class UploadedFile:
    """Fichero subido por el usuario (multipart)."""
    filename: str
    content: bytes


@dataclass
class RunResult:
    summary_rows: List[Dict[str, Any]] = field(default_factory=list)
    per_file: List[Dict[str, Any]] = field(default_factory=list)
    generated_files: Dict[str, bytes] = field(default_factory=dict)
    stats: Dict[str, Any] = field(default_factory=dict)
    log_lines: List[str] = field(default_factory=list)


# ----------------------------------------------------------------------
# Captura de logs (para la "consola" del front)
# ----------------------------------------------------------------------

@contextmanager
def _capture_logs(level: int = logging.INFO) -> Iterator[List[str]]:
    lines: List[str] = []

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            try:
                lines.append(self.format(record))
            except Exception:  # noqa: BLE001
                pass

    handler = _Handler(level=level)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    root = logging.getLogger()
    root.addHandler(handler)
    prev_level = root.level
    if root.level > level:
        root.setLevel(level)
    try:
        yield lines
    finally:
        root.removeHandler(handler)
        root.setLevel(prev_level)


# ----------------------------------------------------------------------
# Workspace temporal
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class _Workspace:
    root: Path
    input_dir: Path
    output_dir: Path
    ruesma_paths: List[Path]
    secotnet_paths: List[Path]


# ----------------------------------------------------------------------
# Runner
# ----------------------------------------------------------------------

class PipelineRunner:
    """
    Orquesta una ejecucion en lote en un tempdir por invocacion.

        runner = PipelineRunner()
        result = runner.run(
            ruesma_files=[UploadedFile("EMP_A.xlsx", b"..."),
                          UploadedFile("EMP_B.xlsx", b"...")],
            secotnet_files=[UploadedFile("A8187...xlsx", b"..."), ...],
        )
    """

    def run(
        self,
        *,
        ruesma_files: Iterable[UploadedFile],
        secotnet_files: Iterable[UploadedFile],
    ) -> RunResult:
        ruesma_list = [f for f in ruesma_files if f and f.content]
        secotnet_list = [f for f in secotnet_files if f and f.content]
        if not ruesma_list:
            raise FlexibleRetribucionError(
                "Debe subir al menos un Excel de Retribucion Flexible (Ruesma)."
            )
        if not secotnet_list:
            raise FlexibleRetribucionError("Debe subir al menos un Excel Secotnet.")

        with self._workspace(ruesma_list, secotnet_list) as ws:
            with _capture_logs() as captured:
                result = self._run_batch(workspace=ws)
            result.log_lines = captured
        return result

    # ------------------------------------------------------------------
    @contextmanager
    def _workspace(
        self,
        ruesma_files: List[UploadedFile],
        secotnet_files: List[UploadedFile],
    ) -> Iterator[_Workspace]:
        tmp_root = Path(tempfile.mkdtemp(prefix="retflex_run_"))
        try:
            input_dir = tmp_root / "input"
            output_dir = tmp_root / "output"
            input_dir.mkdir(parents=True, exist_ok=True)
            output_dir.mkdir(parents=True, exist_ok=True)

            ruesma_paths = self._dump_unique(ruesma_files, input_dir, "RUESMA.xlsx")
            secotnet_paths = self._dump_unique(secotnet_files, input_dir, "secotnet.xlsx")

            yield _Workspace(
                root=tmp_root,
                input_dir=input_dir,
                output_dir=output_dir,
                ruesma_paths=ruesma_paths,
                secotnet_paths=secotnet_paths,
            )
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    def _dump_unique(
        self,
        files: List[UploadedFile],
        input_dir: Path,
        fallback: str,
    ) -> List[Path]:
        """Vuelca ficheros al input_dir evitando colisiones de nombre."""
        paths: List[Path] = []
        seen: set[str] = set()
        for up in files:
            name = self._safe_filename(up.filename, fallback)
            base = name
            i = 1
            while name in seen:
                stem = Path(base).stem
                suf = Path(base).suffix or ".xlsx"
                name = f"{stem}({i}){suf}"
                i += 1
            seen.add(name)
            dst = input_dir / name
            dst.write_bytes(up.content)
            paths.append(dst)
        return paths

    @staticmethod
    def _safe_filename(name: str, fallback: str) -> str:
        clean = Path(name or "").name
        return clean or fallback

    # ------------------------------------------------------------------
    def _run_batch(self, *, workspace: _Workspace) -> RunResult:
        base = Settings.from_env()
        settings = replace(
            base,
            output_dir=workspace.output_dir,
            export_summary_csv=False,  # construimos un CSV combinado nosotros
        )
        mapping = settings.mapping

        # 1) Leer y CONCATENAR todos los Ruesma UNA sola vez.
        combined_mapping = read_ruesma_mapping(
            workspace.ruesma_paths, mapping.allowed_concepts
        )
        log.info(
            "Ruesma: %s fichero(s) concatenados -> %s trabajador(es) con importes.",
            len(workspace.ruesma_paths), len(combined_mapping),
        )

        single = ProcessFlexibleRetribucionUseCase(settings=settings)

        summary_rows: List[Dict[str, Any]] = []
        per_file: List[Dict[str, Any]] = []
        generated: Dict[str, bytes] = {}
        processed = skipped = errored = 0

        # 2) Aplicar el mapping combinado a cada Secotnet.
        for path in workspace.secotnet_paths:
            display = path.name
            try:
                if not has_workers(
                    path,
                    nif_header=mapping.nif_header,
                    record_type_col=mapping.record_type_col,
                    record_type_value=mapping.record_type_value,
                ):
                    skipped += 1
                    per_file.append({
                        "fichero": display,
                        "estado": "omitido (sin trabajadores)",
                        "filas_aplicadas": 0,
                        "salida": "",
                    })
                    log.info("[SKIP] %s (sin trabajadores)", display)
                    continue

                ctx = single.execute(
                    ruesma_xlsx="",  # no se usa: mapping inyectado
                    secotnet_xlsx=str(path),
                    mapping_by_dni=combined_mapping,
                )
                rows = ctx.summary_rows or []
                for row in rows:
                    summary_rows.append(dict(row))

                if len(rows) > 0:
                    # Solo los ficheros con filas aplicadas generan un Excel de salida.
                    out_name = ""
                    if ctx.output_xlsx:
                        out_path = Path(ctx.output_xlsx)
                        if out_path.exists():
                            out_name = out_path.name
                            generated[f"rellenos/{out_name}"] = out_path.read_bytes()
                    processed += 1
                    per_file.append({
                        "fichero": display,
                        "estado": "procesado",
                        "filas_aplicadas": len(rows),
                        "salida": out_name,
                    })
                    log.info("[OK] %s -> %s (%s filas)", display, out_name, len(rows))
                else:
                    # Tiene trabajadores pero ninguno casa con el Ruesma: no se
                    # genera salida (no hay nada que volcar).
                    skipped += 1
                    per_file.append({
                        "fichero": display,
                        "estado": "sin coincidencias (no se genera salida)",
                        "filas_aplicadas": 0,
                        "salida": "",
                    })
                    log.info("[SKIP] %s (sin coincidencias)", display)

            except FlexibleRetribucionError as ex:
                errored += 1
                per_file.append({
                    "fichero": display,
                    "estado": f"error: {ex}",
                    "filas_aplicadas": 0,
                    "salida": "",
                })
                log.error("[ERROR] %s -> %s", display, ex)
            except Exception as ex:  # noqa: BLE001
                errored += 1
                per_file.append({
                    "fichero": display,
                    "estado": f"error no controlado: {ex}",
                    "filas_aplicadas": 0,
                    "salida": "",
                })
                log.exception("[ERROR] %s", display)

        if base.export_summary_csv and summary_rows:
            generated["resumen_retribucion_flexible.xlsx"] = self._summary_xlsx_bytes(summary_rows)

        stats: Dict[str, Any] = {
            "empresas_ruesma": len(workspace.ruesma_paths),
            "ficheros_total": len(workspace.secotnet_paths),
            "procesados": processed,
            "omitidos": skipped,
            "errores": errored,
            "filas_aplicadas": len(summary_rows),
            "trabajadores_afectados": len({r.get("dni") for r in summary_rows if r.get("dni")}),
            "rellenos_generados": sum(1 for k in generated if k.startswith("rellenos/")),
        }

        return RunResult(
            summary_rows=summary_rows,
            per_file=per_file,
            generated_files=generated,
            stats=stats,
        )

    @staticmethod
    def _summary_xlsx_bytes(rows: List[Dict[str, Any]]) -> bytes:
        if not rows:
            return b""
        headers = ["trabajador", "row", "dni", "concepto", "importe", "columna"]
        wb = Workbook()
        ws = wb.active
        ws.title = "Resumen"
        ws.append(headers)
        for r in rows:
            ws.append([r.get(h) for h in headers])
        # Anchos de columna comodos
        for idx, h in enumerate(headers, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = max(12, len(h) + 2)
        bio = io.BytesIO()
        wb.save(bio)
        return bio.getvalue()
