# Script de contrôle de la qualité du code (MedStream AI)
# Aligné avec les outils étudiés dans le cours (Ruff, Black, Pytest)

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " 1. Vérification du formatage avec Black " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
black --check src tests

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host " 2. Analyse statique du code avec Ruff   " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
ruff check src tests

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host " 3. Exécution des tests unitaires Pytest " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
pytest
