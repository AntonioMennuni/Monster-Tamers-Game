<# Start an isolated environment and run Bruno security requests against the real Gateway. #>
param([switch]$KeepRunning)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$compose = @('compose', '-p', 'monster-tamers-access-tests', '-f', (Join-Path $projectRoot 'backend/docker-compose.yml'), '-f', (Join-Path $projectRoot 'backend/compose.security.yaml'))
function Invoke-Compose {
    param([string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    & docker @compose @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
    if ($LASTEXITCODE -ne 0) { throw "Docker returned exit code $LASTEXITCODE" }
}
$passed = $false
try {
    Invoke-Compose -Arguments @('down', '--volumes', '--remove-orphans')
    Invoke-Compose -Arguments @('--profile', 'tests', 'build')
    Invoke-Compose -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')
    # Administrative fixture provisioning uses the CLI, not a public endpoint.
    $password = (Get-Content -LiteralPath (Join-Path $projectRoot 'backend/secrets/test-admin-password') -Raw).Trim()
    $password | & docker @compose exec -T auth python manage.py security-admin --role admin --player-id security-admin
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create the fixture administrator.' }
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--rm', '--no-deps', 'runner')
    $passed = $true
    Write-Host 'All Bruno security checks passed.'
} finally {
    if (-not $passed) { Invoke-Compose -Arguments @('logs', '--tail', '20', 'auth', 'api-gateway') }
    if (-not ($passed -and $KeepRunning)) { Invoke-Compose -Arguments @('down', '--volumes', '--remove-orphans') }
}
