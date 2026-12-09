# Start an isolated Docker Compose environment and run Bruno against the real Gateway.
# Unless KeepRunning is selected, remove the test containers, networks, and volumes afterward.
param([switch]$KeepRunning)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$compose = @('compose', '-p', 'monster-tamers-access-tests', '-f', (Join-Path $projectRoot 'backend/docker-compose.yml'), '-f', (Join-Path $projectRoot 'backend/compose.security.yaml'))
function Invoke-Compose {
    param([string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    & docker @compose @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
    if ($LASTEXITCODE -ne 0) { throw "Docker ha restituito $LASTEXITCODE" }
}
$passed = $false
try {
    Invoke-Compose -Arguments @('down', '--volumes', '--remove-orphans')
    Invoke-Compose -Arguments @('--profile', 'tests', 'build')
    Invoke-Compose -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')
    # Administrative fixture provisioning uses a CLI, not a public HTTP endpoint.
    $password = (Get-Content -LiteralPath (Join-Path $projectRoot 'backend/secrets/test-admin-password') -Raw).Trim()
    $password | & docker @compose exec -T auth python manage.py security-admin --role admin --player-id security-admin
    if ($LASTEXITCODE -ne 0) { throw 'Creazione amministratore di fixture fallita.' }
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--rm', '--no-deps', 'runner')
    $passed = $true
    Write-Host 'Tutte le prove Bruno di sicurezza sono passate.'
} finally {
    if (-not $passed) { Invoke-Compose -Arguments @('logs', '--tail', '20', 'auth', 'api-gateway') }
    if (-not ($passed -and $KeepRunning)) { Invoke-Compose -Arguments @('down', '--volumes', '--remove-orphans') }
}
