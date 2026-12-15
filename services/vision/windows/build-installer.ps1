$ErrorActionPreference = "Stop"
# Builds dist\Smart-Store-Vision-Setup.exe on Windows: the embeddable Python with the shelf packages goes in
# build\python, then Inno Setup packs it with the app. Needs Python 3.12 (python on PATH) and Inno Setup 6.

$windowsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$setupScript = Join-Path $windowsDir "setup.iss"
$visionDir = (Resolve-Path (Join-Path $windowsDir "..")).Path
$distDir = Join-Path $visionDir "dist"
$pythonDir = Join-Path $visionDir "build\python"
$pythonVersion = "3.12.10"  # the last 3.12 with an embeddable zip on python.org

if (-not (Test-Path (Join-Path $pythonDir "python.exe"))) {
    New-Item -ItemType Directory -Force -Path $pythonDir | Out-Null
    $zip = Join-Path $env:TEMP "python-$pythonVersion-embed-amd64.zip"
    Invoke-WebRequest "https://www.python.org/ftp/python/$pythonVersion/python-$pythonVersion-embed-amd64.zip" -OutFile $zip
    Expand-Archive $zip -DestinationPath $pythonDir -Force
    # The ._pth replaces sys.path: '..' is the app folder (shelf.py and friends), Lib\site-packages the wheels.
    Set-Content -Path (Join-Path $pythonDir "python312._pth") -Encoding ascii -Value @(
        "python312.zip", ".", "Lib\site-packages", "..", "import site")
    # Wheels only, for Windows x64 + Python 3.12, whatever Python runs pip here.
    python -m pip install --target (Join-Path $pythonDir "Lib\site-packages") --only-binary=:all: `
        --platform win_amd64 --python-version 3.12 -r (Join-Path $visionDir "requirements-shelf.txt")
    if ($LASTEXITCODE -ne 0) { throw "pip failed with exit code $LASTEXITCODE" }
}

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
