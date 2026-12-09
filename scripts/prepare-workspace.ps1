# Create a runnable local copy because Docker cannot reliably use Google Drive bind mounts.
# Keep the original sources in the project directory and launch the temporary copy instead.
# Secrets remain on this computer and are excluded from Git and container images.
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$sha = [System.Security.Cryptography.SHA256]::Create()
$id = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($projectRoot)))).Replace('-', '').Substring(0, 12)
$runRoot = Join-Path ([IO.Path]::GetTempPath()) "MonsterTamers-$id"
New-Item -ItemType Directory -Force -Path $runRoot | Out-Null
# Bruno collection generators can rename requests. Remove stale YAML files from the
# temporary copy when the corresponding source file no longer exists, preventing duplicates.
# Restrict this cleanup to .yml files inside the copied Bruno collection.
$brunoCopy = Join-Path $runRoot 'backend/tests/bruno'
$runPrefix = [IO.Path]::GetFullPath($runRoot).TrimEnd('\') + '\'
if (Test-Path -LiteralPath $brunoCopy) {
    Get-ChildItem -LiteralPath $brunoCopy -Recurse -File -Filter '*.yml' | ForEach-Object {
        $copyPath = [IO.Path]::GetFullPath($_.FullName)
        if (-not $copyPath.StartsWith($runPrefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Percorso inatteso nella collezione temporanea: pulizia annullata.'
        }
        $relative = $copyPath.Substring($runPrefix.Length)
        if (-not (Test-Path -LiteralPath (Join-Path $projectRoot $relative))) {
            Remove-Item -LiteralPath $copyPath -Force
        }
    }
}
foreach ($folder in @('backend', 'frontend', 'scripts', 'docs', '.github')) {
    $source = Join-Path $projectRoot $folder
    if (-not (Test-Path -LiteralPath $source)) { continue }
    Get-ChildItem -LiteralPath $source -Recurse -File -Force | Where-Object {
        $_.Name -ne 'desktop.ini' -and $_.FullName -notmatch '[\\/](__pycache__|node_modules|results)[\\/]'
    } | ForEach-Object {
        $relative = $_.FullName.Substring($projectRoot.Length + 1)
        $destination = Join-Path $runRoot $relative
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination) | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $destination -Force
    }
}
foreach ($file in @('README.md', 'THREAT_MODEL.md', 'trivy-secret.yaml', '.gitignore', '.dockerignore')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $file) -Destination (Join-Path $runRoot $file) -Force
}
Write-Output $runRoot
