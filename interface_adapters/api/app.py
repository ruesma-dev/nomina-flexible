# interface_adapters/api/app.py
from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from application.use_cases.process_flexible_retribucion import ProcessFlexibleRetribucionUseCase
from config.settings import Settings

app = FastAPI(title="Flexible Retribucion Service", version="1.0.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/process")
async def process(
    ruesma: UploadFile = File(...),
    secotnet: UploadFile = File(...),
):
    settings = Settings.from_env()
    use_case = ProcessFlexibleRetribucionUseCase(settings=settings)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_dir_path = Path(tmp_dir)

        ruesma_path = tmp_dir_path / ruesma.filename
        secotnet_path = tmp_dir_path / secotnet.filename

        ruesma_path.write_bytes(await ruesma.read())
        secotnet_path.write_bytes(await secotnet.read())

        ctx = use_case.execute(str(ruesma_path), str(secotnet_path))

    if not ctx.output_xlsx:
        return JSONResponse(status_code=500, content={"error": "No se generó el fichero de salida."})

    return FileResponse(
        path=ctx.output_xlsx,
        filename=Path(ctx.output_xlsx).name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
