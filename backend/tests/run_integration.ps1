<#
Esegue le quattro fasi di integrazione con lo stesso Gateway e gli stessi servizi
del prototipo, in un progetto Docker separato. Fermare Giocatori nel momento
giusto richiede un comando esterno a Bruno: questa e l'unica fase concorrente.
I risultati attesi sono nei file YAML; questo script prepara e coordina le prove.
#>
param(
    # Utile per aprire Bruno e ispezionare l'ambiente dopo una prova riuscita.
    [switch]$KeepRunning
)
$ErrorActionPreference = 'Stop'
# Docker e Bruno producono testo UTF-8; manteniamo leggibili anche i simboli della CLI.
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
    # In Windows PowerShell 5.1 Docker scrive progressi anche su stderr.
    # Li mostriamo come testo e valutiamo l'esito tramite il codice del processo.
    $ErrorActionPreference = 'Continue'
    & docker @composeArgs @Arguments 2>&1 | ForEach-Object { Write-Host $_.ToString() }
    if ($LASTEXITCODE -ne 0) { throw "Comando Docker fallito, codice $LASTEXITCODE : $Arguments" }
}

function Invoke-Bruno {
    param([string]$Phase)
    # --no-deps e necessario nella fase di guasto: il runner non deve riavviare Giocatori.
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--no-deps', '--rm',
        'runner', 'run', "integration/$Phase", '--env', 'integration-docker', '--bail')
}

function Get-RecoveryProfileReads {
    # Il servizio registra un evento strutturato dopo ogni lettura riuscita. Contiamo solo la lettura del profilo
    # di questo giocatore: le altre prove non possono attivare il segnale.
    $ErrorActionPreference = 'Continue'
    $lines = & docker @composeArgs logs --no-color --no-log-prefix players 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'Impossibile leggere i log di Giocatori.' }
    return @($lines | Select-String '"event":"profile_read","user":"integration-recovery"').Count
}

try {
    # Ripartiamo solo con il nostro progetto di prova, anche dopo -KeepRunning.
    Invoke-Compose -Arguments @('down')
    Write-Host 'Costruzione di servizi reali, preparazione e runner...'
    Invoke-Compose -Arguments @('--profile', 'tests', 'build')
    Write-Host 'Avvio degli undici container backend di integrazione...'
    Invoke-Compose -Arguments @('up', '-d', '--wait', '--wait-timeout', '240')

    # La password casuale passa da stdin, non dagli argomenti della CLI.
    $fixturePassword = (Get-Content -LiteralPath (Join-Path $projectRoot 'backend/secrets/test-admin-password') -Raw).Trim()
    $fixturePassword | & docker @composeArgs exec -T auth python manage.py security-admin --role admin --player-id security-admin
    if ($LASTEXITCODE -ne 0) { throw 'Creazione della fixture amministrativa fallita.' }
    Invoke-Compose -Arguments @('--profile', 'tests', 'run', '--no-deps', '--rm', 'prepare')
    Invoke-Bruno -Phase '01-flusso'

    # La richiesta di incontro legge prima il profilo, poi aspetta cinque secondi.
    # Avviamo Bruno in un processo separato per poter fermare Giocatori in mezzo.
    # Il segnale viene dai log reali, senza aggiungere endpoint al codice del gioco.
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

    # Ripartiamo con lo stesso database di Giocatori: il recupero deve completare
    # l'incontro salvato e riconoscere l'incremento gia applicato da Collezione.
    # --no-deps e --no-recreate impediscono di ricreare il MySQL temporaneo:
    # una ricreazione cancellerebbe la fixture e falserebbe la prova di recupero.
    Invoke-Compose -Arguments @('up', '-d', '--no-deps', '--no-recreate', '--wait', '--wait-timeout', '180', 'players')
    Invoke-Bruno -Phase '03-recupero'

    # Riavviamo i processi applicativi mantenendo vivi i MySQL. Le letture
    # successive dimostrano che profili, collezioni e storico non erano in RAM.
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
    # In caso di errore mostriamo i log prima di eliminare soltanto questo ambiente.
    if (-not $passed) { Invoke-Compose -Arguments @('logs', '--tail', '35', 'api-gateway', 'us14-encounters', 'players') }
    if ($passed -and $KeepRunning) {
        Write-Host 'Ambiente mantenuto su https://localhost:5300; i dati contengono gia gli incontri della suite.'
    } else {
        Invoke-Compose -Arguments @('down')
    }
}
