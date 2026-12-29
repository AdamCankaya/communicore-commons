param([ValidateSet("classic", "pavilion", "basil")][string]$Roster, [switch]$Demo)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$python = ".venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    Write-Host "Preparing a private Python environment..."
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
    $installed = $false
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        Write-Host "Installing Python dependencies (attempt $attempt/3)..."
        & $python -m pip install --retries 3 --timeout 30 -r requirements.txt
        if ($LASTEXITCODE -eq 0) { $installed = $true; break }
        if ($attempt -lt 3) { Start-Sleep -Seconds ($attempt * 2) }
    }
    if (!$installed) { Write-Error "Dependency installation failed. Check your network, then run Start-CommuniCore.bat again to retry."; exit 1 }
    New-Item -ItemType File -Path .venv\.installed -Force | Out-Null
}
Write-Host "Starting CommuniCore..."
$command = "launch"
$launchOptions = @()
if ($Demo) { $command = "demo"; $launchOptions += "--open" }
if ($Roster) { $launchOptions += @("--roster", $Roster) }
& $python -m communicore $command @launchOptions
exit $LASTEXITCODE
