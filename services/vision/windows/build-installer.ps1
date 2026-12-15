$ErrorActionPreference = "Stop"

$windowsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$setupScript = Join-Path $windowsDir "setup.iss"
$visionDir = (Resolve-Path (Join-Path $windowsDir "..")).Path
$distDir = Join-Path $visionDir "dist"
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if (-not $iscc) {
    throw "Inno Setup 6 is required. Install it, then run this script again."
}

New-Item -ItemType Directory -Force -Path $distDir | Out-Null
& $iscc $setupScript
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed with exit code $LASTEXITCODE"
}

$setupExe = Join-Path $distDir "Smart-Store-Vision-Setup.exe"
if (-not (Test-Path $setupExe)) {
    throw "Installer was not created: $setupExe"
}

Write-Host "Created $setupExe"
