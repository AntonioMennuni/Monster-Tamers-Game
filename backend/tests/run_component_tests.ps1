<# Run the four real component suites one at a time with offline-signed tokens.
   JWT verification remains enabled, and Auth is not started as a component dependency. #>
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
foreach ($component in @('catalog', 'players', 'collection', 'encounters')) {
    $compose = @('compose', '-f', (Join-Path $projectRoot "backend/compose.$component.yaml"))
    function Invoke-Component {
        param([string[]]$Arguments)
        $ErrorActionPreference = 'Continue'
        & docker @compose @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
        if ($LASTEXITCODE -ne 0) { throw "Component $component failed with exit code $LASTEXITCODE" }
    }
    try {
        Invoke-Component -Arguments @('down')
        Invoke-Component -Arguments @('--profile', 'tests', 'build')
        Invoke-Component -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')
        Invoke-Component -Arguments @('--profile', 'tests', 'run', '--rm', '--no-deps', 'runner')
    } finally { Invoke-Component -Arguments @('down') }
}
Write-Host 'All component suites passed.'
