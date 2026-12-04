$ErrorActionPreference = 'Stop'

# Resolve project root from scripts/ directory
$projectRoot = Split-Path -Path $PSScriptRoot -Parent
$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'

if (-not (Test-Path $pythonExe)) {
    Write-Error "Python executable not found at: $pythonExe"
    Write-Host "Create/activate your virtual environment first (.venv)."
    exit 1
}

# Verify uvicorn is available in the current venv
$checkCmd = "& '$pythonExe' -c 'import uvicorn'"
try {
    Invoke-Expression $checkCmd | Out-Null
} catch {
    Write-Error "uvicorn is not installed in this virtual environment."
    Write-Host "Install it with: $pythonExe -m pip install fastapi uvicorn pydantic"
    exit 1
}

$serverCmd = "`$env:SESSION_BACKEND_START_URL = ''; `$env:SESSION_BACKEND_STOP_URL = ''; & '$pythonExe' -m uvicorn api.app:app --host 127.0.0.1 --port 8000"

# Open one PowerShell window and keep it open.
Start-Process -FilePath 'powershell.exe' -ArgumentList @(
    '-NoExit',
    '-ExecutionPolicy', 'Bypass',
    '-Command', $serverCmd
) -WorkingDirectory $projectRoot

Write-Host "Started local FastAPI server: http://127.0.0.1:8000"
Write-Host "Workout app: http://127.0.0.1:8000/"
Write-Host "Mirror page: http://127.0.0.1:8000/mirror"
