# Run four integration phases against the real Gateway and services in an isolated
# Docker Compose project. This script coordinates the Players outage that Bruno
# cannot trigger itself; expected HTTP results remain in the Bruno YAML requests.
param(
    # Keep the stack available for inspection after a successful run.
    [switch]$KeepRunning
)
$ErrorActionPreference = 'Stop'
# Docker and Bruno emit UTF-8 output; preserve CLI symbols in Windows PowerShell.
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$composeArgs = @('compose', '-p', 'monster-tamers-integration', '-f',
    (Join-Path $projectRoot 'backend/docker-compose.yml'), '-f',
    (Join-Path $projectRoot 'backend/compose.integration.yaml'))
$faultJob = $null
$passed = $false

function Invoke-Compose {
    param([string[]]$Arguments)
    # Windows PowerShell 5.1 may receive Docker progress output on stderr.
    # Display it as text and use the process exit code to determine success.
    $ErrorActionPreference = 'Continue'
    & docker @composeArgs @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
    if ($LASTEXITCODE -ne 0) { throw "Comando Docker fallito, codice $LASTEXITCODE : $Arguments" }
}

function Invoke-Bruno {
    param([string]$Phase)
    # --no-deps is required during the outage phase so the runner cannot restart Players.
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--no-deps', '--rm',
        'runner', 'run', "integration/$Phase", '--env', 'integration-docker', '--bail')
}

function Get-RecoveryProfileReads {
    # Players emits a structured event after a successful profile read. Count only
    # this fixture player's event so unrelated requests cannot trigger the outage.
    $ErrorActionPreference = 'Continue'
    $lines = & docker @composeArgs logs --no-color --no-log-prefix players 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'Impossibile leggere i log di Giocatori.' }
    return @($lines | Select-String '"event":"profile_read","user":"integration-recovery"').Count
}

try {
    # Reset only this test project, including when a previous run used KeepRunning.
    Invoke-Compose -Arguments @('down')
    Write-Host 'Costruzione di servizi reali, preparazione e runner...'
    Invoke-Compose -Arguments @('--profile', 'tests', 'build')
    Write-Host 'Avvio degli undici container backend di integrazione...'
    Invoke-Compose -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')

    # Pass the random fixture password on stdin, not in command-line arguments.
    $fixturePassword = (Get-Content -LiteralPath (Join-Path $projectRoot 'backend/secrets/test-admin-password') -Raw).Trim()
    $fixturePassword | & docker @composeArgs exec -T auth python manage.py security-admin --role admin --player-id security-admin
    if ($LASTEXITCODE -ne 0) { throw 'Creazione della fixture amministrativa fallita.' }
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--no-deps', '--rm', 'prepare')
    Invoke-Bruno -Phase '01-flusso'

    # Encounter processing reads the profile before its configured delay. Run Bruno
    # separately so Players can be stopped between that read and XP crediting.
    # The trigger comes from real service logs; no game endpoint is added for testing.
    $previousReads = Get-RecoveryProfileReads
    $faultJob = Start-Job -ArgumentList (,$composeArgs) -ScriptBlock {
        param($DockerArguments)
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        $output = & docker @DockerArguments --profile tests run --no-deps --rm runner run integration/02-guasto --env integration-docker --bail 2>&1
        $code = $LASTEXITCODE
        $output | ForEach-Object { $_.ToString() }
        if ($code -ne 0) { throw "Fase guasto fallita: $code" }
    }
    $deadline = [DateTime]::UtcNow.AddSeconds(35)
    $profileReadObserved = $false
    while ([DateTime]::UtcNow -lt $deadline) {
        if ((Get-RecoveryProfileReads) -gt $previousReads) {
            $profileReadObserved = $true
            break
        }
        if ($faultJob.State -in @('Completed', 'Failed', 'Stopped')) { break }
        Start-Sleep -Milliseconds 150
    }
    if (-not $profileReadObserved) { throw 'La lettura del profilo non e stata osservata: il guasto non e stato applicato.' }
    Write-Host 'Profilo letto: arresto reale di Giocatori prima dell accredito XP...'
    Invoke-Compose -Arguments @('stop', '-t', '1', 'players')
    $null = Wait-Job -Job $faultJob -Timeout 40
    if ($faultJob.State -ne 'Completed') {
        Receive-Job -Job $faultJob
        throw 'La fase di guasto non si e conclusa correttamente.'
    }
    Receive-Job -Job $faultJob -ErrorAction Stop

    # Restart Players against the same database: recovery must finish the saved
    # encounter and recognize the collection effect that was already applied.
    # --no-deps and --no-recreate preserve the temporary MySQL fixture and make
    # the recovery check meaningful.
    Invoke-Compose -Arguments @('up', '-d', '--no-deps', '--no-recreate', '--wait', '--wait-timeout', '180', 'players')
    Invoke-Bruno -Phase '03-recupero'

    # Restart application processes while keeping MySQL alive. Subsequent reads
    # prove profiles, collections, and encounter history persisted outside RAM.
    Invoke-Compose -Arguments @('restart', 'players', 'us06-collection', 'us14-encounters')
    Invoke-Compose -Arguments @('up', '-d', '--no-recreate', '--wait', '--wait-timeout', '180')
    Invoke-Bruno -Phase '04-persistenza'
    $passed = $true
    Write-Host 'Tutte le fasi di integrazione sono superate.'
}
finally {
    if ($null -ne $faultJob) {
        if ($faultJob.State -eq 'Running') { Stop-Job -Job $faultJob }
        Remove-Job -Job $faultJob -Force
    }
    # On failure, print useful logs before removing only this isolated environment.
    if (-not $passed) { Invoke-Compose -Arguments @('logs', '--tail', '35', 'api-gateway', 'us14-encounters', 'players') }
    if ($passed -and $KeepRunning) {
        Write-Host 'Ambiente mantenuto su https://localhost:5300; i dati contengono gia gli incontri della suite.'
    } else {
        Invoke-Compose -Arguments @('down')
    }
}
