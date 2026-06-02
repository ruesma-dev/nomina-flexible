# deploy.ps1
# ============================================================================
# Publica el backend (Azure Function App) del microservicio retribucion-flexible.
#
# Requisitos previos (una sola vez, ver README):
#   - Azure Functions Core Tools v4  (npm i -g azure-functions-core-tools@4)
#   - El recurso Function App  func-retribucion-flexible-ruesma  ya creado
#     (Flex Consumption, Python 3.12, region spaincentral) y "linked" a la SWA.
#
# Que hace:
#   1. Valida sesion/tenant de Azure CLI.
#   2. Fija App Settings de produccion (AUTH_DISABLED=false + flags).
#   3. Publica el codigo con `func azure functionapp publish`.
#
# Uso:
#   az login --tenant 12d28010-1dd7-4689-9d16-7af8fc5519b8
#   cd C:\Users\pgris\PycharmProjects\retribucion-flexible
#   .\deploy.ps1
# ============================================================================

$ErrorActionPreference = "Stop"

# ----- Configuracion --------------------------------------------------------
$RG        = "rg-sigrid-dev-data-api"
$TENANT    = "12d28010-1dd7-4689-9d16-7af8fc5519b8"
$FUNC_NAME = "func-retribucion-flexible-ruesma"

function Section($m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Ok($m)      { Write-Host "    $m" -ForegroundColor Green }
function Warn($m)    { Write-Host "    $m" -ForegroundColor Yellow }

# ----- Validaciones ---------------------------------------------------------
Section "Validando entorno"
$CURRENT_TENANT = az account show --query tenantId -o tsv 2>$null
if (-not $CURRENT_TENANT) { Write-Error "No hay sesion en Azure CLI. Ejecuta: az login --tenant $TENANT" }
if ($CURRENT_TENANT -ne $TENANT) { Write-Error "Tenant activo $CURRENT_TENANT != Ruesma $TENANT." }
Ok "Sesion Azure CLI en tenant Ruesma OK"

$funcExists = az functionapp list --resource-group $RG --query "[?name=='$FUNC_NAME'] | length(@)" -o tsv
if ($funcExists -eq "0") {
    Write-Error "No existe la Function App '$FUNC_NAME'. Creala primero (ver README, seccion Despliegue)."
}
Ok "Function App $FUNC_NAME encontrada"

# ----- 1) App Settings ------------------------------------------------------
Section "1) Fijando App Settings de produccion"
az functionapp config appsettings set --name $FUNC_NAME --resource-group $RG `
    --settings `
        "AUTH_DISABLED=false" `
        "OVERWRITE_EXISTING=true" `
        "EXPORT_SUMMARY_CSV=true" `
        "OUTPUT_APPEND_TIMESTAMP=false" `
    --output none
if ($LASTEXITCODE -ne 0) { throw "Fallo al fijar App Settings" }
Ok "App Settings aplicados (AUTH_DISABLED=false)"

# ----- 2) Publicar codigo ---------------------------------------------------
Section "2) Publicando codigo (func azure functionapp publish)"
func azure functionapp publish $FUNC_NAME --python
if ($LASTEXITCODE -ne 0) { throw "func publish fallo" }

Write-Host ""
Write-Host "================== BACKEND PUBLICADO ==================" -ForegroundColor Green
Write-Host "Function App: $FUNC_NAME" -ForegroundColor White
Write-Host "Endpoints:    /api/health  ·  /api/run" -ForegroundColor White
Write-Host "Recuerda: la SWA del front debe estar 'linked' a esta Function." -ForegroundColor Yellow
Write-Host "=======================================================" -ForegroundColor Green
