# CMMS-SENAI — deploy completo no Azure (Windows PowerShell).
# Cria Resource Group, PostgreSQL Flexible Server, plano B1 e dois Web Apps
# (backend Django e frontend Vue), gera segredos locais e faz o primeiro deploy
# de ambos os códigos via `az webapp deploy`.
#
# Uso:
#   .\infra\deploy.ps1
#   .\infra\deploy.ps1 -ResourceGroup meu-rg -Location brazilsouth
#
# Requisitos: Azure CLI (az) autenticado, uv, Node.js/npm, curl/Invoke-WebRequest.

[CmdletBinding()]
param(
    [string]$Prefix = 'cmms-senai',
    [string]$Location = 'brazilsouth',
    [string]$ResourceGroup = '',
    [string]$DbAdmin = 'cmmsadmin',
    [string]$DbName = 'cmms',
    [string]$AppSku = 'F1',
    [bool]$AllowLocalIp = $true
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$StateDir = Join-Path $Root '.azure'
$StatePath = Join-Path $StateDir 'state.json'
$Template = Join-Path $Root 'infra\main.bicep'
$BuildDir = Join-Path $StateDir 'build'

New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

function New-RandomString {
    param([int]$Length = 32, [string]$Charset = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789')
    $chars = $Charset.ToCharArray()
    -join (1..$Length | ForEach-Object { $chars[(Get-Random -Maximum $chars.Length)] })
}

if (Test-Path $StatePath) {
    $state = Get-Content $StatePath -Raw | ConvertFrom-Json
} else {
    $suffix = -join (1..6 | ForEach-Object { 'abcdefghijklmnopqrstuvwxyz0123456789'[(Get-Random -Maximum 36)] })
    $defaultResourceGroup = if ($ResourceGroup) { $ResourceGroup } else { "cmms-senai-rg-$suffix" }
    $state = [pscustomobject]@{
        Suffix           = $suffix
        ResourceGroup    = $defaultResourceGroup
        Location         = $Location
        Prefix           = $Prefix
        DbAdmin          = $DbAdmin
        DbName           = $DbName
        DbPassword       = (New-RandomString -Length 32)
        DjangoSecretKey  = (New-RandomString -Length 64)
    }
    $state | ConvertTo-Json -Depth 5 | Set-Content -Path $StatePath -Encoding utf8
    try {
        icacls $StatePath /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
    } catch {
        Write-Warning "Não foi possível restringir a ACL de $StatePath."
    }
}

if ($ResourceGroup) { $state.ResourceGroup = $ResourceGroup }
if ($Location) { $state.Location = $Location }
if ($Prefix) { $state.Prefix = $Prefix }
$state | ConvertTo-Json -Depth 5 | Set-Content -Path $StatePath -Encoding utf8

foreach ($command in @('az', 'uv', 'node', 'npm')) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
        throw "Comando '$command' não encontrado no PATH."
    }
}

Write-Host '==> Verificando login no Azure'
& az account show --output none 2>$null
if ($LASTEXITCODE -ne 0) {
    throw 'Faça login primeiro: az login'
}
$subscriptionId = (& az account show --query id -o tsv)
$subscriptionName = (& az account show --query name -o tsv)
Write-Host "    assinatura: $subscriptionName ($subscriptionId)"

& az bicep version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host '==> Instalando Bicep CLI'
    & az bicep install
}

Write-Host "==> Criando/atualizando Resource Group $($state.ResourceGroup) em $($state.Location)"
& az group create --name $state.ResourceGroup --location $state.Location --output none
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o Resource Group.' }

$localIp = ''
if ($AllowLocalIp) {
    try {
        $localIp = (Invoke-RestMethod -Uri 'https://api.ipify.org' -TimeoutSec 5).Trim()
        if ($localIp) { Write-Host "==> Liberando acesso local ao PostgreSQL para $localIp" }
    } catch {
        Write-Warning 'Não foi possível obter o IP público local; siga apenas com Azure Services.'
    }
}

$locationCandidates = @($state.Location, 'eastus2', 'centralus', 'westus2', 'eastus') |
    Select-Object -Unique
$deploymentName = ''
$chosenLocation = ''
foreach ($candidate in $locationCandidates) {
    $attemptName = "cmms-senai-$($state.Suffix)-$candidate-$(Get-Date -Format 'yyyyMMddHHmmss')"
    Write-Host "==> Executando Bicep em $candidate com SKU $AppSku ($attemptName)"
    $azArgs = @(
        'deployment', 'group', 'create',
        '--resource-group', $state.ResourceGroup,
        '--name', $attemptName,
        '--template-file', $Template,
        '--parameters',
        "prefix=$($state.Prefix)",
        "location=$candidate",
        "suffix=$($state.Suffix)",
        "dbAdminLogin=$($state.DbAdmin)",
        "dbAdminPassword=$($state.DbPassword)",
        "appServicePlanSku=$AppSku",
        "djangoSecretKey=$($state.DjangoSecretKey)",
        "databaseName=$($state.DbName)",
        "developerIpAddress=$localIp",
        '--output', 'none'
    )
    $deployOutput = & az @azArgs 2>&1
    $deployStatus = $LASTEXITCODE
    $deployText = ($deployOutput -join "`n")
    if ($deployText) { Write-Host $deployText }
    if ($deployStatus -eq 0) {
        $deploymentName = $attemptName
        $chosenLocation = $candidate
        break
    }
    if ($deployText -match 'SubscriptionIsOverQuotaForSku') {
        Write-Warning "Sem cota de $AppSku em $candidate; tentando próxima região..."
        continue
    }
    throw "Deployment Bicep falhou em $candidate (exit $deployStatus)."
}

if (-not $chosenLocation) {
    throw @"
Nenhuma região testada tem cota para $AppSku (App Service).
Solicite cota em https://aka.ms/azure-quota (Provider: App Service, SKU: $AppSku)
e rode novamente com -AppSku B1, por exemplo.
"@
}

if ($chosenLocation -ne $state.Location) {
    Write-Warning "Região escolhida: $chosenLocation (a original $($state.Location) não tinha cota)."
    $state.Location = $chosenLocation
    $state | ConvertTo-Json -Depth 5 | Set-Content -Path $StatePath -Encoding utf8
}

$outputsJson = & az deployment group show `
    --resource-group $state.ResourceGroup `
    --name $deploymentName `
    --query properties.outputs -o json
if ($LASTEXITCODE -ne 0) { throw 'Falha ao obter outputs do Bicep.' }
$outputs = ($outputsJson -join "`n") | ConvertFrom-Json
$backendApp = $outputs.backendAppName.value
$frontendApp = $outputs.frontendAppName.value
$backendUrl = $outputs.backendUrl.value
$frontendUrl = $outputs.frontendUrl.value
$databaseHost = $outputs.databaseHost.value

Write-Host '==> Preparando artefatos'
Remove-Item -Recurse -Force $BuildDir -ErrorAction SilentlyContinue
$stageBackend = Join-Path $BuildDir 'stage-backend'
$stageFrontend = Join-Path $BuildDir 'stage-frontend'
New-Item -ItemType Directory -Force -Path $stageBackend | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stageBackend 'scripts') | Out-Null
New-Item -ItemType Directory -Force -Path $stageFrontend | Out-Null

Copy-Item -Path (Join-Path $Root 'backend') -Destination (Join-Path $stageBackend 'backend') -Recurse -Force
Copy-Item -Path (Join-Path $Root 'scripts\startup.sh') -Destination (Join-Path $stageBackend 'scripts\startup.sh') -Force

# O backend serve o .zip do app edge a partir de edge/dist (irmão de backend/).
$edgeDist = Join-Path $Root 'edge\dist'
if (Test-Path $edgeDist) {
    Copy-Item -Path $edgeDist -Destination (Join-Path $stageBackend 'edge\dist') -Recurse -Force
} else {
    Write-Warning 'edge/dist ausente: o download do app edge ficará indisponível. Rode edge\build.ps1 antes do deploy.'
}

$backendStageCode = Join-Path $stageBackend 'backend'
Get-ChildItem -Path $backendStageCode -Recurse -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -in @('.venv', '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache') } |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Force (Join-Path $backendStageCode 'db.sqlite3') -ErrorAction SilentlyContinue

Push-Location (Join-Path $Root 'backend')
try {
    & uv export --frozen --no-dev --no-hashes --format requirements-txt |
        Out-File -FilePath (Join-Path $stageBackend 'requirements.txt') -Encoding ascii
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar requirements.txt.' }
} finally {
    Pop-Location
}

$backendZip = Join-Path $BuildDir 'backend.zip'
Compress-Archive -Path (Join-Path $stageBackend '*') -DestinationPath $backendZip -Force

Write-Host '==> Build do frontend'
Push-Location (Join-Path $Root 'frontend')
try {
    & npm ci
    if ($LASTEXITCODE -ne 0) { throw 'Falha no npm ci.' }
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Falha no build do frontend.' }
} finally {
    Pop-Location
}
Copy-Item -Path (Join-Path $Root 'frontend\dist') -Destination (Join-Path $stageFrontend 'dist') -Recurse -Force
Copy-Item -Path (Join-Path $Root 'frontend\server.mjs') -Destination (Join-Path $stageFrontend 'server.mjs') -Force
$frontendZip = Join-Path $BuildDir 'frontend.zip'
Compress-Archive -Path (Join-Path $stageFrontend '*') -DestinationPath $frontendZip -Force

Write-Host "==> Deploy do backend (App Service: $backendApp)"
& az webapp deploy --resource-group $state.ResourceGroup --name $backendApp --src-path $backendZip --type zip --clean true
if ($LASTEXITCODE -ne 0) { throw 'Falha no deploy do backend.' }

Write-Host "==> Deploy do frontend (App Service: $frontendApp)"
& az webapp deploy --resource-group $state.ResourceGroup --name $frontendApp --src-path $frontendZip --type zip --clean true
if ($LASTEXITCODE -ne 0) { throw 'Falha no deploy do frontend.' }

function Wait-Url {
    param([string]$Url, [string]$Label, [int]$Attempts = 60)
    for ($i = 1; $i -le $Attempts; $i++) {
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 10
            if ($response.StatusCode -eq 200) {
                Write-Host "    $Label respondeu 200"
                return $true
            }
        } catch {
            # aplicação ainda inicializando
        }
        Start-Sleep -Seconds 10
    }
    Write-Warning "$Label não respondeu 200 em $($Attempts * 10)s."
    return $false
}

Write-Host '==> Aguardando backend (migrate/collectstatic no startup)'
Wait-Url -Url "$backendUrl/api/v1/health" -Label 'backend' -Attempts 60 | Out-Null
Write-Host '==> Aguardando frontend'
Wait-Url -Url "$frontendUrl/healthz" -Label 'frontend' -Attempts 30 | Out-Null

$pipelineVars = @"
# Variáveis para cadastrar na pipeline do Azure DevOps (não são segredos).
backendAppName=$backendApp
frontendAppName=$frontendApp
resourceGroupName=$($state.ResourceGroup)
backendUrl=$backendUrl
frontendUrl=$frontendUrl
"@
$pipelineVars | Set-Content -Path (Join-Path $StateDir 'pipeline-variables.env') -Encoding ascii

Write-Host ''
Write-Host '======================================================================'
Write-Host ' Deploy concluído'
Write-Host '======================================================================'
Write-Host " Assinatura:        $subscriptionName"
Write-Host " Resource group:    $($state.ResourceGroup)"
Write-Host " Backend:           $backendUrl"
Write-Host " Frontend:          $frontendUrl"
Write-Host " PostgreSQL:        $databaseHost (db=$($state.DbName), user=$($state.DbAdmin))"
Write-Host " Plano App Service: $AppSku Linux (dois apps)"
Write-Host ''
Write-Host " Segredos e nomes ficaram em: $StatePath (ignorado pelo git)."
Write-Host " Variáveis da pipeline em:    $(Join-Path $StateDir 'pipeline-variables.env')"
Write-Host ''
Write-Host ' Cadastre no Azure DevOps (Pipelines > Variables):'
Write-Host '   azureSubscription = nome da service connection (ex.: cmms-azure)'
Write-Host "   backendAppName    = $backendApp"
Write-Host "   frontendAppName   = $frontendApp"
Write-Host "   resourceGroupName = $($state.ResourceGroup)"
Write-Host '======================================================================'
