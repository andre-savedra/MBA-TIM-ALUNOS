# Verifica segredos versionados e falha (exit 1) quando encontra credenciais.
# Uso: pwsh -File scripts/check-secrets.ps1 [-Root <caminho>]

param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
$patterns = @(
    'SECRET_KEY\s*=\s*["''][A-Za-z0-9_\-]{16,}',
    'POWERBI_CLIENT_SECRET\s*=\s*["'']?[A-Za-z0-9_\-\.~]{8,}',
    'MQTT_PASSWORD\s*=\s*["'']?[^\s"'']{6,}',
    'postgres(ql)?://[^:\s]+:[^@\s]+@',
    '-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',
    'AKIA[0-9A-Z]{16}'
)

# Linhas que apenas leem o ambiente ou usam valores de exemplo não são segredos.
$allowedLine = 'os\.environ|getenv|dev-only|troque|example|CHANGEME|your-|localhost:5432'

$skipDirs = @('node_modules', '.git', '.venv', 'dist', 'coverage', '.tmp', '.tools', 'staticfiles', '__pycache__')
$skipFiles = @('.env.example', 'check-secrets.ps1', 'check-secrets.sh', '.env')

$files = Get-ChildItem -Path $Root -Recurse -File -Force -ErrorAction SilentlyContinue |
    Where-Object {
        $relative = $_.FullName.Substring($Root.Length).TrimStart('\', '/')
        $parts = $relative -split '[\\/]'
        ($parts | Where-Object { $skipDirs -contains $_ }).Count -eq 0 -and
        $skipFiles -notcontains $_.Name -and
        $_.Length -lt 2MB
    }

$findings = @()
foreach ($file in $files) {
    $lines = Get-Content -LiteralPath $file.FullName -ErrorAction SilentlyContinue
    if (-not $lines) { continue }

    foreach ($line in $lines) {
        if ($line -match $allowedLine) { continue }
        foreach ($pattern in $patterns) {
            if ($line -match $pattern) {
                $findings += [pscustomobject]@{
                    File    = $file.FullName.Substring($Root.Length + 1)
                    Pattern = $pattern
                }
                break
            }
        }
    }
}

if ($findings.Count -gt 0) {
    Write-Host 'Segredos encontrados em arquivos versionados:' -ForegroundColor Red
    $findings | Format-Table -AutoSize | Out-String | Write-Host
    exit 1
}

Write-Host "Nenhum segredo encontrado em $($files.Count) arquivos verificados." -ForegroundColor Green
exit 0
