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

---

## 🌐 API en Production & Chaîne MLOps (`v1.0.0`)

- **API Live (Render Docker)** : https://medstream-ai-mlops.onrender.com/docs
- **Endpoints exposés** : `GET /`, `GET /health`, `POST /analyze`, `POST /predict`, `POST /triage` (modèle `@champion` MLflow), `GET /metrics` (Prometheus)
- **Qualité SonarQube Cloud** : Quality Gate `Passed` (`ReddaOutkida_medstream-ai-mlops`, couverture > 96%)
- **Pipeline CI/CD GitHub Actions** (`.github/workflows/ci-cd.yml`) : 6 jobs chaînés (`quality` → `tests` → `sonarqube` → `training` → `performance` → `deploy`)

---

## 📊 Observabilité Continue (Prometheus & Grafana)

```powershell
cd monitoring
docker compose up -d
```
- **Prometheus** : http://localhost:9090 (scrape HTTPS de `medstream-ai-mlops.onrender.com/metrics` toutes les 15s)
- **Grafana** : http://localhost:3000 (`admin` / `admin`) — Dashboard *MedStream AI — Production Monitoring* (9 panneaux) + 3 règles d'alerte provisionnées (`alerts.yml`).

---

## 📑 Rapports Techniques (LaTeX / PDF)

| Phase | Contenu | Rapport |
| :--- | :--- | :--- |
| **Phase 1** (`v0.1.0`) | Cadrage, SOLID, GitFlow, Ruff/Black | [rapport_phase_1.pdf](reports/phase_1/rapport_phase_1.pdf) |
| **Phase 2** (`v0.2.0`) | API REST FastAPI, Pydantic, Pytest & Couverture | [rapport_phase_2.pdf](reports/phase_2/rapport_phase_2.pdf) |
| **Phase 3** (`v0.3.0`) | MLflow Tracking, Comparaison & Model Registry (`@champion`) | [rapport_phase_3.pdf](reports/phase_3/rapport_phase_3.pdf) |
| **Phase 4** (`v0.4.0`) | Apache JMeter (1 vs 4 workers) & Docker Multi-Stage | [rapport_phase_4.pdf](reports/phase_4/rapport_phase_4.pdf) |
| **Phase 5** (`v0.5.0`) | GitHub Actions 6 jobs, SonarCloud Quality Gate & Render | [rapport_phase_5.pdf](reports/phase_5/rapport_phase_5.pdf) |
| **Phase 6** (`v1.0.0`) | Monitoring Prometheus & Grafana, Alertes & Bilan Soutenance | [rapport_phase_6.pdf](reports/phase_6/rapport_phase_6.pdf) |
