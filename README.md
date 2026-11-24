# MedStream AI — Real-Time Clinical Dictation & Structured Extraction

[![Python Version](https://img.shields.io/badge/Python-3.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Code Style: Black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Linter: Ruff](https://img.shields.io/badge/linter-ruff-red.svg)](https://github.com/astral-sh/ruff)
[![Testing: Pytest](https://img.shields.io/badge/testing-pytest-yellow.svg)](https://pytest.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Projet fil rouge du module **Déploiement des Systèmes Intelligents** (2026-2027) — Enseignant : **M. ESSABBAR DRISS**.

---

## 🎯 Objectif du Projet

Transformer un composant d'intelligence artificielle clinique (Transcription vocale streaming + Extraction structurée par LLM) en un système intelligent complet, fiable, scalable, conteneurisé, supervisé et maintenable selon les meilleures pratiques **MLOps & LLMOps**.

---

## 📂 Documentation & Livrables

- 📄 [Cahier des Charges & Cadrage Métier](docs/cadrage_projet.md) (Semaine 1)
- 🏗️ [Spécification de l'Architecture Cible & Principes SOLID](docs/architecture_cible.md) (Semaine 1 & 2)
- 📋 [Rapport de Synthèse du Premier Livrable](docs/LIVRABLE_SEANCES_1_ET_2.md) (Synthèse pour soutenance)

---

## 🚀 Démarrage Rapide

### 1. Cloner et configurer l'environnement
```powershell
# Cloner le dépôt
git clone <URL_DU_DEPOT>
cd "MedStream AI"

# Créer un environnement virtuel
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Installer le projet en mode éditable avec les dépendances dev
pip install -e ".[dev,providers]"
```

### 2. Configuration des variables d'environnement
```powershell
Copy-Item .env.example .env
# Renseigner vos clés API dans le fichier .env
```

### 3. Contrôle de la Qualité Logicielle (Outils du cours)
```powershell
# Vérification du formatage Black (PEP 8)
black --check src tests

# Analyse statique avec Ruff
ruff check src tests

# Exécution des tests unitaires Pytest
pytest
```
Ou simplement via le script automatisé :
```powershell
.\scripts\check_quality.ps1
```

---

## 🧩 Architecture Logicielle & Principes SOLID

Le code dans `src/medstream/` est découpé selon les principes de conception orientée objet (SOLID) étudiés en cours :
- **S (Single Responsibility)** : Découplage strict entre le caviardage PHI (`PHISanitizerService`), l'extraction LLM (`GeminiClinicalExtractor`) et l'orchestration (`ClinicalPipeline`).
- **O (Open/Closed)** : Ouvert à de nouveaux moteurs d'inférence (Whisper, Ollama) sans modification de l'orchestrateur.
- **L (Liskov Substitution)** : Remplacement transparent des fournisseurs d'extraction via l'interface `ClinicalExtractionProvider`.
- **I (Interface Segregation)** : Interfaces fines et spécialisées (`TranscriptionProvider`, `SanitizerProvider`, etc.).
- **D (Dependency Inversion)** : Injection des abstractions dans le pipeline métier.
