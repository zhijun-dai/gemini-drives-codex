param(
    [string]$BundlePath = (Join-Path $env:USERPROFILE '.agents\_wsl_skills_bundle.tar')
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $BundlePath)) {
    throw "Bundle not found: $BundlePath"
}

$stageDir = Join-Path $env:USERPROFILE '.agents\_win_extract_stage'
if (Test-Path $stageDir) {
    Remove-Item $stageDir -Recurse -Force
}
New-Item -ItemType Directory -Path $stageDir -Force | Out-Null

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if ($pythonCmd) {
    & python -c "import sys, tarfile; tar = tarfile.open(sys.argv[1], 'r:*', encoding='utf-8'); tar.extractall(sys.argv[2], filter='data'); tar.close()" $BundlePath $stageDir
    if ($LASTEXITCODE -ne 0) {
        throw "python tarfile extraction failed with exit code $LASTEXITCODE"
    }
} else {
    & tar.exe -xf $BundlePath -C $stageDir
    if ($LASTEXITCODE -ne 0) {
        throw "tar.exe extraction failed with exit code $LASTEXITCODE"
    }
}

$targets = @(
    (Join-Path $env:USERPROFILE '.agents\skills'),
    (Join-Path $env:USERPROFILE '.codex\skills'),
    (Join-Path $env:USERPROFILE '.claude\skills')
)

foreach ($dst in $targets) {
    if (-not (Test-Path $dst)) {
        New-Item -ItemType Directory -Path $dst -Force | Out-Null
    }
    & robocopy $stageDir $dst /E /MT:16 /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed for $dst with exit code $LASTEXITCODE"
    }
}

Remove-Item $stageDir -Recurse -Force
Remove-Item $BundlePath -Force
Write-Host "Applied skills bundle to .agents, .codex, and .claude on Windows NTFS."
