# interface_adapters/controllers/cli_controller.py
from __future__ import annotations

import argparse

from application.use_cases.process_flexible_retribucion_batch import ProcessFlexibleRetribucionBatchUseCase
from config.settings import Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flex_retrib_service",
        description=(
            "Rellena múltiples Excel destino con importes de retribución flexible "
            "desde el Excel Ruesma. Si no pasas rutas por CLI, se leen del .env."
        ),
    )

    # Overrides opcionales
    parser.add_argument("--ruesma", required=False, default=None, help="Ruta al Excel Ruesma (override del .env).")
    parser.add_argument(
        "--targets-dir",
        required=False,
        default=None,
        help="Carpeta con Excels destino (override TARGET_DIR).",
    )
    parser.add_argument(
        "--targets-glob",
        required=False,
        default=None,
        help="Patrón de fichero (override TARGET_GLOB). Ej: *.xlsx",
    )
    parser.add_argument("--env", required=False, default=None, help="Ruta opcional a fichero .env")
    return parser


def run_cli(args: list[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(args=args)

    settings = Settings.from_env(ns.env)
    ruesma_path = settings.resolve_ruesma_path(ns.ruesma)
    target_paths = settings.resolve_target_paths(ns.targets_dir, ns.targets_glob)

    if not target_paths:
        print("No hay ficheros destino que cumplan TARGET_GLOB en TARGET_DIR.")
        return 0

    use_case = ProcessFlexibleRetribucionBatchUseCase(settings=settings)
    result = use_case.execute(ruesma_xlsx=str(ruesma_path), target_xlsx_paths=[str(p) for p in target_paths])

    print(f"Destino(s) encontrados: {len(target_paths)}")
    print(f"Procesados: {result.processed_count} | Omitidos sin trabajadores: {result.skipped_count} | Errores: {result.error_count}")

    for item in result.items:
        if item.skipped_no_workers:
            print(f"[SKIP] {item.input_xlsx} (sin trabajadores)")
            continue
        if item.error:
            print(f"[ERROR] {item.input_xlsx} -> {item.error}")
            continue

        print(f"[OK] {item.input_xlsx}")
        print(f"     Output: {item.output_xlsx}")
        if item.summary_csv:
            print(f"     CSV:    {item.summary_csv}")
        print(f"     Filas aplicadas: {item.applied_rows}")

    return 0 if result.error_count == 0 else 1
