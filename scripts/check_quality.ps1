# Script de contrôle de la qualité du code (MedStream AI — Phase 2)
# Outils du cours : Black (PEP 8), Ruff (linting), Pytest + Coverage (SonarQube)

$ErrorActionPreference = "Stop"

$venvPython = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $py = $venvPython
} else {
    $py = "python"
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " 1. Vérification du formatage avec Black " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
& $py -m black --check src tests

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host " 2. Analyse statique du code avec Ruff   " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
& $py -m ruff check src tests

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host " 3. Tests unitaires Pytest & Couverture  " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
& $py -m pytest -v --cov-report=html
