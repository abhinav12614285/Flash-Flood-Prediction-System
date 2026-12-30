# Reproducible Week 0 setup script for Member A (Windows PowerShell)
# Usage: .\setup_env.ps1

$ErrorActionPreference = "Stop"

# Prefer Python 3.14/3.13/3.12 for prebuilt scientific wheels (rasterio, xgboost, etc.)
$pyArgs = $null
foreach ($ver in @("-3.14", "-3.13", "-3.12")) {
    try {
        & py $ver --version *> $null
        if ($LASTEXITCODE -eq 0) {
            $pyArgs = @($ver)
            break
        }
    } catch {}
}

if (-not (Test-Path ".venv")) {
    if ($pyArgs) {
        Write-Host "Creating .venv with py $($pyArgs -join ' ')..."
        & py @pyArgs -m venv .venv
    } else {
        Write-Host "Creating .venv with default python..."
        python -m venv .venv
    }
}

$venvPy = ".venv\Scripts\python.exe"
Write-Host "Upgrading pip..."
& $venvPy -m pip install --upgrade pip

Write-Host "Installing Member A requirements..."
& $venvPy -m pip install --only-binary=:all: -r requirements.txt

Write-Host "Running environment check..."
& $venvPy src/check_env.py
