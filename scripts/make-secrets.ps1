# Generate missing local secrets; -Force rotates TLS certificates only.
param([switch]$Force)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$outputDir = Join-Path $projectRoot 'backend\secrets'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
# Prefer an available Python installation and avoid installing packages on the host.
$candidates = @('python')
foreach ($candidate in $candidates) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        # In Windows PowerShell 5.1, Python stderr can become a terminating error
        # even when redirected. Suppress that behavior for this dependency probe;
        # if the module is unavailable, the Docker fallback below is used.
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
# Use a temporary local directory because cloud-drive desktop.ini placeholders can
# interfere with Docker file copies. Transfer only actual secret files.
$transferRoot = Join-Path ([IO.Path]::GetTempPath()) ("MonsterTamers-secrets-" + [Guid]::NewGuid().ToString('N'))
$seedDir = Join-Path $transferRoot 'seed'
$generatedDir = Join-Path $transferRoot 'generated'
New-Item -ItemType Directory -Force -Path $seedDir, $generatedDir | Out-Null
$containerId = $null

# Copy secret files recursively while omitting Windows Explorer metadata files.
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

# Preserve existing keys as seed data, generate in the helper container, and copy results back.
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
    # Remove only the uniquely named temporary directory created by this invocation.
    $resolvedTransfer = (Resolve-Path -LiteralPath $transferRoot).Path
    $tempPrefix = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
    if (-not $resolvedTransfer.StartsWith($tempPrefix, [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Leaf $resolvedTransfer) -notlike 'MonsterTamers-secrets-*') {
        throw 'Percorso temporaneo inatteso: pulizia annullata.'
    }
    Remove-Item -LiteralPath $resolvedTransfer -Recurse -Force
}
