# flex_retrib_service

Servicio para rellenar el Excel Secotnet (A81873903_....xlsx) usando como fuente
el Excel **DATOS RETRIBUCION FLEXIBLE RUESMA.xlsx**.

## Mapping de conceptos (Ruesma -> columnas Secotnet)

- `2.1.4.` -> `R.Flexible Guarderia`
- `2.1.1.` -> `R. Flexible T. Restaurante`
- `2.1.2.` -> `R. Flexible T. Transporte`
- `2.1.3.` -> `Imp. mes seg.salud por beneficiario`

Se hace match por **DNI/NIF**.

## Ejecución por CLI

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt

copy .env.example .env
.venv\Scripts\python main.py --ruesma "C:\ruta\DATOS RETRIBUCION FLEXIBLE RUESMA.xlsx" --secotnet "C:\ruta\A81873903_....xlsx"
```

El resultado se guarda en `OUTPUT_DIR` con sufijo `_RELLENO_YYYYMMDD_HHMMSS.xlsx`.

## Ejecución como API (FastAPI)

```bash
.venv\Scripts\uvicorn interface_adapters.api.app:app --host 0.0.0.0 --port 8000
```

Endpoint:
- `POST /process` (multipart form) con archivos `ruesma` y `secotnet`.
