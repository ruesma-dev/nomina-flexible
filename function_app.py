# function_app.py
"""
Azure Functions HTTP trigger para el microservicio retribucion-flexible.

Endpoints:
    GET  /api/health
        Healthcheck simple (200 OK).

    POST /api/run
        multipart/form-data con:
          - ruesma    (file, multi): uno o varios Excel de Retribucion Flexible
                              (Ruesma). Requerido, al menos uno. Si se suben
                              varios (p.ej. de varias empresas) se concatenan
                              internamente sumando por DNI/concepto.
          - secotnet  (file, multi): uno o varios Excel Secotnet a rellenar.
                              Requerido, al menos uno.
        headers:
          - X-MS-CLIENT-PRINCIPAL: lo inyecta Azure Static Web Apps tras login
            con Entra ID. Si falta (y AUTH_DISABLED != true) -> 401.

Diseno (identico al patron de nominas-extras):
  - Confiamos en SWA: si la Function esta "linked" a la SWA, el unico camino
    de entrada es el proxy de SWA, que SIEMPRE inyecta X-MS-CLIENT-PRINCIPAL si
    hay login. Si la Function se expone directa, ese header NO llega y el
    endpoint responde 401 (segunda capa de defensa).
  - Respuesta JSON: tablas como list-of-dicts + xlsx/csv en base64.
  - No persistimos nada: el runner usa tempdir y lo limpia.

Modelo Azure Functions Python v2 (decorators).
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

import azure.functions as func

from application.pipeline_runner import PipelineRunner, UploadedFile

log = logging.getLogger("function_app")

app = func.FunctionApp()


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def _principal_from_header(req: func.HttpRequest) -> Optional[Dict[str, Any]]:
    """Decodifica X-MS-CLIENT-PRINCIPAL (base64 JSON) inyectado por SWA."""
    raw = req.headers.get("x-ms-client-principal")
    if not raw:
        return None
    try:
        decoded = base64.b64decode(raw).decode("utf-8")
        return json.loads(decoded)
    except Exception:  # noqa: BLE001
        return None


def _require_auth(req: func.HttpRequest) -> Optional[func.HttpResponse]:
    """Devuelve 401 si no hay principal valido. AUTH_DISABLED=true lo salta (dev)."""
    if os.getenv("AUTH_DISABLED", "false").strip().lower() in {"1", "true", "yes"}:
        return None
    principal = _principal_from_header(req)
    if principal is None or not principal.get("userId"):
        return func.HttpResponse(
            json.dumps({"error": "Unauthorized. Login required."}),
            status_code=401,
            mimetype="application/json",
        )
    return None


def _json_response(payload: Dict[str, Any], status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps(payload, ensure_ascii=False, default=str),
        status_code=status,
        mimetype="application/json",
    )


def _collect_files(req: func.HttpRequest, field_name: str) -> List[UploadedFile]:
    """Recoge todos los ficheros subidos bajo `field_name` (multi-valor)."""
    out: List[UploadedFile] = []
    files_dict = getattr(req, "files", None)
    if files_dict is None:
        return out
    getlist = getattr(files_dict, "getlist", None)
    if callable(getlist):
        for f in getlist(field_name):
            if getattr(f, "filename", ""):
                out.append(UploadedFile(filename=f.filename, content=f.stream.read()))
    else:
        f = files_dict.get(field_name)
        if f is not None and getattr(f, "filename", ""):
            out.append(UploadedFile(filename=f.filename, content=f.stream.read()))
    return out


# ----------------------------------------------------------------------
# Endpoints
# ----------------------------------------------------------------------

@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _json_response({"status": "ok", "service": "retribucion-flexible"})


@app.route(route="run", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
def run(req: func.HttpRequest) -> func.HttpResponse:
    """
    Rellena los Secotnet subidos con los importes de retribucion flexible del
    Excel Ruesma. Devuelve resumen + xlsx rellenados en base64.
    """
    # 1) Auth
    unauth = _require_auth(req)
    if unauth is not None:
        return unauth

    t0 = time.time()

    # 2) Parse multipart
    ruesma_files = _collect_files(req, "ruesma")
    if not ruesma_files:
        return _json_response(
            {"error": "Debe subir al menos un Excel de Retribucion Flexible en el campo 'ruesma'."},
            status=400,
        )

    secotnet_files = _collect_files(req, "secotnet")
    if not secotnet_files:
        return _json_response(
            {"error": "Debe subir al menos un Excel Secotnet en el campo 'secotnet'."},
            status=400,
        )

    # 3) Ejecutar el pipeline en lote
    try:
        runner = PipelineRunner()
        result = runner.run(ruesma_files=ruesma_files, secotnet_files=secotnet_files)
    except Exception as exc:  # noqa: BLE001
        log.exception("Pipeline fallo")
        return _json_response(
            {"error": "Error ejecutando el pipeline.", "detail": str(exc)},
            status=500,
        )

    elapsed = round(time.time() - t0, 2)

    # 4) Construir payload JSON
    files_b64 = {
        name: base64.b64encode(data).decode("ascii")
        for name, data in result.generated_files.items()
    }
    payload = {
        "stats": result.stats,
        "elapsed_s": elapsed,
        "tables": {
            "summary": result.summary_rows,
            "per_file": result.per_file,
        },
        "files_b64": files_b64,
        "log_lines": result.log_lines,
    }
    return _json_response(payload)
