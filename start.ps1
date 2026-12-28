param([ValidateSet("classic", "pavilion", "basil")][string]$Roster)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$python = ".venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    if (Test-Path "C:\Program Files\Python313\python.exe") {
        & "C:\Program Files\Python313\python.exe" -m venv .venv
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -m venv .venv
    } elseif (Test-Path "$env:LOCALAPPDATA\Python\pythoncore-3.14-64\python.exe") {
        & "$env:LOCALAPPDATA\Python\pythoncore-3.14-64\python.exe" -m venv .venv
    } else {
        throw "Install Python 3.13+ with the Python launcher."
    }
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& $python -c "import sys; assert sys.version_info >= (3,13), 'Python 3.13+ required'"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$marker = Get-Item .venv\.installed -ErrorAction SilentlyContinue
& $python -c "import fastapi, uvicorn, jsonschema, tomlkit"
if ($LASTEXITCODE -or !$marker -or (Get-Item pyproject.toml).LastWriteTime -gt $marker.LastWriteTime -or (Get-Item requirements.txt).LastWriteTime -gt $marker.LastWriteTime) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    New-Item -ItemType File -Path .venv\.installed -Force | Out-Null
}
$launchOptions = @()
if ($Roster) { $launchOptions = @("--roster", $Roster) }
& $python -m communicore launch @launchOptions
exit $LASTEXITCODE
