#Requires -Version 5.1
# Compila o app edge para Windows, Linux e macOS (universal) sem CGO.
# Uso: powershell -ExecutionPolicy Bypass -File build.ps1
#      pwsh -File build.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dist = Join-Path $Root "dist"
$SliceDir = Join-Path $Dist ".slices"

# --- toolchain -----------------------------------------------------------------
$goExe = $null
$goCommand = Get-Command go -ErrorAction SilentlyContinue
if ($goCommand) {
    $goExe = $goCommand.Source
}
if (-not $goExe) {
    $candidate = Join-Path $Root "..\.tools\go\go\bin\go.exe"
    if (Test-Path $candidate) {
        $goExe = (Resolve-Path $candidate).Path
    }
}
if (-not $goExe) {
    throw "Go nao encontrado. Instale o Go 1.22+ ou extraia o toolchain em CMMS\.tools\go (go\bin\go.exe)."
}

$goRoot = $null
if ($goCommand) {
    $goRoot = (& $goExe env GOROOT).Trim()
}
if (-not $goRoot) {
    $goRoot = Split-Path -Parent (Split-Path -Parent $goExe)
}
$toolsRoot = Join-Path $Root "..\.tools"
New-Item -ItemType Directory -Force -Path $toolsRoot | Out-Null
$toolsRoot = (Resolve-Path $toolsRoot).Path
$tmpRoot = Join-Path $toolsRoot "tmp"
New-Item -ItemType Directory -Force -Path $tmpRoot | Out-Null
$env:GOROOT = $goRoot
$env:GOPATH = Join-Path $toolsRoot "gopath"
$env:GOCACHE = Join-Path $toolsRoot "gocache"
$env:GOTMPDIR = $tmpRoot
$env:TMP = $tmpRoot
$env:TEMP = $tmpRoot
$env:GOFLAGS = "-mod=mod"
$env:GOTOOLCHAIN = "local"
$env:CGO_ENABLED = "0"
$env:PATH = (Split-Path -Parent $goExe) + ";" + $env:PATH

Write-Host "Go: $((& $goExe version))"
Write-Host "GOROOT: $env:GOROOT"

Push-Location $Root
try {
    Write-Host ""
    Write-Host "== go test ./... =="
    & $goExe test ./...
    if ($LASTEXITCODE -ne 0) {
        throw "go test ./... falhou (codigo $LASTEXITCODE)"
    }

    New-Item -ItemType Directory -Force -Path $Dist | Out-Null
    New-Item -ItemType Directory -Force -Path $SliceDir | Out-Null

    function Invoke-EdgeBuild {
        param(
            [string]$TargetOS,
            [string]$TargetArch,
            [string]$Output
        )
        $env:GOOS = $TargetOS
        $env:GOARCH = $TargetArch
        Write-Host ""
        Write-Host "== go build $TargetOS/$TargetArch -> $Output =="
        & $goExe build -trimpath -buildvcs=false -ldflags "-s -w" -o $Output .
        if ($LASTEXITCODE -ne 0) {
            throw "go build falhou para $TargetOS/$TargetArch (codigo $LASTEXITCODE)"
        }
    }

    $windowsBinary = Join-Path $Dist "cmms-edge-windows-amd64.exe"
    $linuxBinary = Join-Path $Dist "cmms-edge-linux-amd64"
    $macARM64 = Join-Path $SliceDir "cmms-edge-darwin-arm64"
    $macAMD64 = Join-Path $SliceDir "cmms-edge-darwin-amd64"
    $macUniversal = Join-Path $Dist "cmms-edge-macos-universal"

    Invoke-EdgeBuild -TargetOS "windows" -TargetArch "amd64" -Output $windowsBinary
    Invoke-EdgeBuild -TargetOS "linux" -TargetArch "amd64" -Output $linuxBinary
    Invoke-EdgeBuild -TargetOS "darwin" -TargetArch "arm64" -Output $macARM64
    Invoke-EdgeBuild -TargetOS "darwin" -TargetArch "amd64" -Output $macAMD64

    # go run precisa do toolchain nativo: limpa GOOS/GOARCH antes.
    Remove-Item Env:GOOS -ErrorAction SilentlyContinue
    Remove-Item Env:GOARCH -ErrorAction SilentlyContinue
    Write-Host ""
    Write-Host "== unindo slices darwin/arm64 + darwin/amd64 (Mach-O fat) =="
    & $goExe run ./cmd/fat -arm64 $macARM64 -amd64 $macAMD64 -out $macUniversal
    if ($LASTEXITCODE -ne 0) {
        throw "montagem do binario universal falhou (codigo $LASTEXITCODE)"
    }
    Remove-Item -Recurse -Force $SliceDir

    Write-Host ""
    Write-Host "Binarios gerados:"
    foreach ($name in @("cmms-edge-windows-amd64.exe", "cmms-edge-linux-amd64", "cmms-edge-macos-universal")) {
        $item = Get-Item (Join-Path $Dist $name)
        Write-Host ("  {0}  ({1:N0} bytes)" -f $item.FullName, $item.Length)
    }
}
finally {
    Remove-Item Env:GOOS -ErrorAction SilentlyContinue
    Remove-Item Env:GOARCH -ErrorAction SilentlyContinue
    Pop-Location
}
