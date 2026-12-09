# Generate local TLS certificates and service secrets without overwriting existing data keys by default.
param([switch]$Force)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$outputDir = Join-Path $projectRoot 'backend\secrets'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
# Preferiamo Python gia disponibile, senza installare pacchetti nel sistema.
$candidates = @('python')
foreach ($candidate in $candidates) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        # In Windows PowerShell 5.1 lo stderr di Python puo diventare un errore
        # terminante anche con 2>$null. Durante questo solo controllo lasciamo
        # proseguire lo script: se il pacchetto manca, usiamo Docker piu sotto.
        $previousErrorAction = $ErrorActionPreference
        $pythonReady = $false
        try {
            $ErrorActionPreference = 'Continue'
            & $candidate -c 'import cryptography' 2>$null
            $pythonReady = ($LASTEXITCODE -eq 0)
        } finally {
            $ErrorActionPreference = $previousErrorAction
        }
        if ($pythonReady) {
            $arguments = @((Join-Path $PSScriptRoot 'generate_secrets.py'), '--out', $outputDir)
            if ($Force) { $arguments += '--rotate-tls' }
            & $candidate @arguments
            if ($LASTEXITCODE -ne 0) { throw 'Generazione dei segreti fallita.' }
            return
        }
    }
}
# Passiamo da una cartella temporanea locale: Drive espone anche desktop.ini
# virtuali che Docker non riesce a riscrivere. Copiamo solo veri secret file.
$transferRoot = Join-Path ([IO.Path]::GetTempPath()) ("MonsterTamers-secrets-" + [Guid]::NewGuid().ToString('N'))
$seedDir = Join-Path $transferRoot 'seed'
$generatedDir = Join-Path $transferRoot 'generated'
New-Item -ItemType Directory -Force -Path $seedDir, $generatedDir | Out-Null
$containerId = $null

function Copy-SecretFiles {
    param([string]$Source, [string]$Destination)
    Get-ChildItem -LiteralPath $Source -Recurse -File -Force | Where-Object {
        $_.Name -ne 'desktop.ini'
    } | ForEach-Object {
        $relative = $_.FullName.Substring($Source.Length + 1)
        $target = Join-Path $Destination $relative
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $target -Force
    }
}

try {
    Copy-SecretFiles -Source $outputDir -Destination $seedDir
    docker build -t monster-tamers-secrets -f (Join-Path $PSScriptRoot 'Dockerfile.secrets') $projectRoot
    if ($LASTEXITCODE -ne 0) { throw 'Build del generatore fallita.' }
    $arguments = @('create', 'monster-tamers-secrets')
    if ($Force) { $arguments += '--rotate-tls' }
    $containerId = (& docker @arguments).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Creazione del generatore fallita.' }
    docker cp "$seedDir/." "${containerId}:/seed/"
    if ($LASTEXITCODE -ne 0) { throw 'Copia dei segreti esistenti fallita.' }
    docker start --attach $containerId
    if ($LASTEXITCODE -ne 0) { throw 'Generazione fallita.' }
    docker cp "${containerId}:/generated/." $generatedDir
    if ($LASTEXITCODE -ne 0) { throw 'Esportazione dei segreti fallita.' }
    Copy-SecretFiles -Source $generatedDir -Destination $outputDir
} finally {
    if ($containerId) { docker rm $containerId | Out-Null }
    # Rimuoviamo soltanto la directory GUID appena creata dentro il Temp locale.
    $resolvedTransfer = (Resolve-Path -LiteralPath $transferRoot).Path
    $tempPrefix = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
    if (-not $resolvedTransfer.StartsWith($tempPrefix, [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Leaf $resolvedTransfer) -notlike 'MonsterTamers-secrets-*') {
        throw 'Percorso temporaneo inatteso: pulizia annullata.'
    }
    Remove-Item -LiteralPath $resolvedTransfer -Recurse -Force
}
