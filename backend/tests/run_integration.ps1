<#
 Run the four integration phases against the same Gateway and services in an isolated
 Docker Compose project. Stopping Players at the required point needs an external
 command; this is the only phase coordinated outside Bruno. Expected results are in
 the YAML requests, while this script prepares and coordinates the test execution.
#>
param(
    # Useful for opening Bruno and inspecting the environment after a successful run.
    [switch]$KeepRunning
)
$ErrorActionPreference = 'Stop'
# Docker and Bruno produce UTF-8 text; keep CLI symbols readable too.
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
    # In Windows PowerShell 5.1, Docker also writes progress to stderr.
    # Display it as text and determine success from the process exit code.
    $ErrorActionPreference = 'Continue'
    & docker @composeArgs @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed with exit code $LASTEXITCODE : $Arguments" }
}

function Invoke-Bruno {
    param([string]$Phase)
    # --no-deps is required during the failure phase; the runner must not restart Players.
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--no-deps', '--rm',
        'runner', 'run', "integration/$Phase", '--env', 'integration-docker', '--bail')
}

function Get-RecoveryProfileReads {
    # The service records a structured event after each successful read. Count only this player's
    # profile read; other tests cannot trigger the signal.
    $ErrorActionPreference = 'Continue'
    $lines = & docker @composeArgs logs --no-color --no-log-prefix players 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'Could not read Players logs.' }
    return @($lines | Select-String '"event":"profile_read","user":"integration-recovery"').Count
}

try {
    # Restart only our test project, including after -KeepRunning.
    Invoke-Compose -Arguments @('down')
    Write-Host 'Building real services, preparation tools, and runner...'
    Invoke-Compose -Arguments @('--profile', 'tests', 'build')
    Write-Host 'Starting the eleven integration backend containers...'
    Invoke-Compose -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')

    # Send the random password through stdin, not as a CLI argument.
    $fixturePassword = (Get-Content -LiteralPath (Join-Path $projectRoot 'backend/secrets/test-admin-password') -Raw).Trim()
    $fixturePassword | & docker @composeArgs exec -T auth python manage.py security-admin --role admin --player-id security-admin
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create the administrative fixture.' }
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--no-deps', '--rm', 'prepare')
    Invoke-Bruno -Phase '01-flusso'

    # The encounter request reads the profile first, then waits five seconds.
    # Run Bruno in a separate process so Players can be stopped in between.
    # Use real logs as the signal; do not add endpoints to the game code.
    $previousReads = Get-RecoveryProfileReads
    $faultJob = Start-Job -ArgumentList (,$composeArgs) -ScriptBlock {
        param($DockerArguments)
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        $output = & docker @DockerArguments --profile tests run --no-deps --rm runner run integration/02-guasto --env integration-docker --bail 2>&1
        $code = $LASTEXITCODE
        $output | ForEach-Object { $_.ToString() }
        if ($code -ne 0) { throw "Failure phase failed with exit code $code" }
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
    if (-not $profileReadObserved) { throw 'The profile read was not observed; the failure was not injected.' }
    Write-Host 'Profile read observed: stopping Players before XP is credited...'
    Invoke-Compose -Arguments @('stop', '-t', '1', 'players')
    $null = Wait-Job -Job $faultJob -Timeout 40
    if ($faultJob.State -ne 'Completed') {
        Receive-Job -Job $faultJob
        throw 'The failure phase did not complete successfully.'
    }
    Receive-Job -Job $faultJob -ErrorAction Stop

    # Restart with the same Players database: recovery must complete the saved
    # encounter and recognize the upgrade already applied by Collection.
    # --no-deps and --no-recreate prevent recreating temporary MySQL; that would
    # delete the fixture and invalidate the recovery test.
    Invoke-Compose -Arguments @('up', '-d', '--no-deps', '--no-recreate', '--wait', '--wait-timeout', '180', 'players')
    Invoke-Bruno -Phase '03-recupero'

    # Restart application processes while keeping MySQL running. Subsequent reads
    # show that profiles, collections, and history were not held in memory.
    Invoke-Compose -Arguments @('restart', 'players', 'us06-collection', 'us14-encounters')
    Invoke-Compose -Arguments @('up', '-d', '--no-recreate', '--wait', '--wait-timeout', '180')
    Invoke-Bruno -Phase '04-persistenza'
    $passed = $true
    Write-Host 'All integration phases passed.'
}
finally {
    if ($null -ne $faultJob) {
        if ($faultJob.State -eq 'Running') { Stop-Job -Job $faultJob }
        Remove-Job -Job $faultJob -Force
    }
    # On failure, show logs before removing only this environment.
    if (-not $passed) { Invoke-Compose -Arguments @('logs', '--tail', '35', 'api-gateway', 'us14-encounters', 'players') }
    if ($passed -and $KeepRunning) {
        Write-Host 'Environment kept at https://localhost:5300; it already contains the suite encounters.'
    } else {
        Invoke-Compose -Arguments @('down')
    }
}
