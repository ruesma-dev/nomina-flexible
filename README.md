# retribucion-flexible (backend)

Microservicio que vuelca los importes de **Retribución Flexible** (Excel Ruesma)
en uno o varios **Excel Secotnet**, casando por DNI/NIF. Mismo patrón que
`nominas-extras`: CLI por carpetas (local) **+** Azure Function HTTP (portal).

## Arquitectura

Arquitectura limpia + pipeline. El núcleo (5 pasos) no cambia entre CLI y HTTP:

```
ReadRuesmaFlexible -> LoadSecotnetWorkbook -> ApplyFlexibleValues
                   -> SaveOutputWorkbook   -> ExportSummaryCsv
```

- **CLI** (`main.py` → `cli_controller`): modo lote sobre carpetas locales (.env).
- **HTTP** (`function_app.py`): los Excel llegan por subida (`ruesma` = uno o
  varios, `secotnet` = uno o varios); `application/pipeline_runner.py` lee y
  **concatena** todos los Ruesma una sola vez (suma por DNI/concepto) y aplica el
  resultado a cada Secotnet en un tempdir por invocación, devolviendo todo en
  memoria (JSON + ficheros en base64). No persiste nada.

Mapeo concepto → columna centralizado en **`config/mapping.yaml`** (fuente única;
antes estaba duplicado en dos pasos).

```
retribucion-flexible/
├── function_app.py                 # HTTP trigger (Azure Functions v2): /api/health, /api/run
├── host.json                       # timeout 5 min, extension bundle v4
├── requirements.txt                # azure-functions, pandas, openpyxl, dotenv, PyYAML
├── local.settings.json             # dev local (AUTH_DISABLED=true, puerto 7073)
├── .funcignore
├── deploy.ps1                       # publica la Function + App Settings
├── main.py                          # entrada CLI (lote por carpetas)
├── .env.example                     # solo necesario para el CLI
├── config/
│   ├── settings.py                  # dirs opcionales (solo CLI) + carga mapping.yaml
│   └── mapping.yaml                 # concepto Ruesma -> columna Secotnet (ÚNICA fuente)
├── domain/
│   ├── errors.py
│   └── mapping.py                   # FlexibleMapping (loader del yaml)
├── application/
│   ├── pipeline_runner.py           # orquestador HTTP por subida (NUEVO)
│   ├── pipeline/pipeline.py
│   ├── pipeline/steps/*.py          # read/load/apply/save/export
│   └── use_cases/*.py               # single + batch
├── infrastructure/excel/*.py        # normalización + introspección Secotnet
└── interface_adapters/controllers/cli_controller.py
```

> **Eliminar tras pegar:** la antigua carpeta `interface_adapters/api/` (FastAPI)
> ya no se usa: la sustituye `function_app.py`. Bórrala del proyecto.

## Discrepancia de conceptos (importante)

El README original decía que `2.1.3` mapeaba a salud. El **código de producción
omite `2.1.3`** e incluye `1.8.0` (Especie Transporte). `mapping.yaml` reproduce
exactamente el comportamiento del código (conceptos `2.1.1`, `2.1.2`, `2.1.4`,
`1.8.0`). Si hay que tratar `2.1.3`, añádelo en el yaml; no se toca código.

## Correr en local (Windows / PyCharm)

```powershell
cd C:\Users\pgris\PycharmProjects\retribucion-flexible
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# func start usa local.settings.json (AUTH_DISABLED=true)
func start --port 7073
```

Verás:
```
Functions:
        health: [GET]  http://localhost:7073/api/health
        run:    [POST] http://localhost:7073/api/run
```

El front (`front-retribucion-flexible`) se levanta en otra terminal con
`python dev_server.py`, que proxia `/api/*` → `http://localhost:7073`.

### CLI (alternativa local por carpetas)

```powershell
copy .env.example .env   # ajusta INPUT_DIR / RUESMA_FILE / TARGET_DIR / OUTPUT_DIR
python main.py
```

## Despliegue a Azure

Patrón idéntico a `nominas-extras`:

1. **Crear la Function App** (una vez): `func-retribucion-flexible-ruesma`,
   Python 3.12, Flex Consumption, región `spaincentral`, RG `rg-sigrid-dev-data-api`.
2. **Link** de la Function a la SWA del front (SWA → APIs → Link).
3. Publicar: `.\deploy.ps1` (fija `AUTH_DISABLED=false` y hace `func azure functionapp publish`).

Con la Function "linked", el único acceso es vía el proxy de la SWA, que inyecta
`X-MS-CLIENT-PRINCIPAL`. Si faltara (acceso directo), `/api/run` responde 401.

## Nota sobre timeouts (cold start)

`host.json` permite hasta 5 min, pero el proxy de la SWA tiene un techo (~45 s) y
Flex Consumption escala a cero (cold start en la 1ª petición). Para lotes grandes
de Secotnet conviene valorar una instancia *always-ready*, o pasar a un esquema
asíncrono (cola + polling). Hoy el lote típico cabe holgado en síncrono.
