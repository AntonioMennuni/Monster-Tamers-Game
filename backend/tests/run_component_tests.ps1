# Run the four real components one at a time with offline-signed test tokens.
# JWT verification remains enabled, and Auth is not started as a component dependency.
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
foreach ($component in @('catalog', 'players', 'collection', 'encounters')) {
    $compose = @('compose', '-f', (Join-Path $projectRoot "backend/compose.$component.yaml"))
    function Invoke-Component {
        param([string[]]$Arguments)
        $ErrorActionPreference = 'Continue'
        & docker @compose @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
        if ($LASTEXITCODE -ne 0) { throw "Componente $component fallito: codice $LASTEXITCODE" }
    }
    try {
        Invoke-Component -Arguments @('down')
        Invoke-Component -Arguments @('--profile', 'tests', 'build')
        Invoke-Component -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')
        Invoke-Component -Arguments @('--profile', 'tests', 'run', '--rm', '--no-deps', 'runner')
    } finally { Invoke-Component -Arguments @('down') }
}
Write-Host 'Tutti i componenti sono passati.'
