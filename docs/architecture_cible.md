# MedStream AI — Architecture Cible du Système Intelligent
## Module : Déploiement des Systèmes Intelligents (2026-2027)
**Enseignant** : M. ESSABBAR DRISS  
**Livrable** : Séance 1 & 2 — Architecture Cible & Principes SOLID

---

## 1. Choix du Mode d'Inférence & d'Hébergement (Chapitre 1 Slide 18)

### 1.1 Mode d'Inférence : Streaming / Événementiel (Temps Réel)
Le cours distingue 3 grands modes d'inférence :
- *Inférence Batch (par lots)* : Inadaptée au besoin immédiat d'assistance du praticien.
- *Inférence Requête/Réponse synchrone* : Bloquante si l'utilisateur doit attendre la fin d'une consultation complète pour obtenir le compte-rendu.
- **Inférence Streaming / Événementielle (Retenue pour MedStream AI)** :
  Le flux audio du microphone est segmenté en micro-paquets (~100 ms) transmis en continu via un canal WebSocket bidirectionnel. Le modèle de transcription produit des hypothèses textuelles en temps réel, et dès qu'un tour de parole se stabilise (*TurnEvent*), un événement asynchrone déclenche l'inférence du modèle d'extraction structurée (LLM).

```mermaid
sequenceDiagram
    autonumber
    actor Medecin as 👨‍⚕️ Praticien
    participant Browser as 🌐 Client Web (Audio API)
    participant Gateway as ⚡ Serveur Passerelle (WS)
    participant STT as 🎙️ Moteur STT Streaming
    participant Pipeline as 🧠 Pipeline Clinique (SOLID)
    participant LLM as 🤖 Modèle IA (Gemini Flash)
    participant Store as 💾 Système de Persistance

    Medecin->>Browser: Dicte l'observation clinique
    Browser->>Gateway: Chunks audio binaires (16kHz PCM16, ~100ms)
    Gateway->>STT: Flux audio continu
    STT-->>Gateway: Hypothèses partielles (Affichage direct)
    STT->>Gateway: Tour de parole finalisé (TurnEvent)
    Gateway->>Pipeline: Segment de texte stabilisé
    Pipeline->>Pipeline: 1. Caviardage PHI (Sanitizer)
    Pipeline->>LLM: 2. Inférence structurée (JSON Schema)
    LLM-->>Pipeline: Entités typées (Négation, Certitude, Posologie)
    Pipeline->>Store: 3. Sauvegarde idempotente
    Pipeline-->>Gateway: Objet ClinicalExtractionResponse
    Gateway-->>Browser: Émission WebSocket des cartes cliniques
    Browser-->>Medecin: Affichage interactif & Badges qualifiés
```

### 1.2 Environnement d'Hébergement
- **Phase de développement / intégration** : Exécution conteneurisée portable (Docker Compose).
- **Cible de production (Chapitres 8 & 11)** : Déploiement hybride ou Cloud managé (ex. GCP / AWS) avec orchestration de conteneurs (Kubernetes / Minikube) garantissant la scalabilité horizontale sous charge.

---

## 2. Décomposition selon les Normes ISO/IEC 22989:2022 & 5338:2023 (Chapitre 1 Slides 10-11)

L'architecture de MedStream AI se décompose en 10 blocs normalisés :

```mermaid
flowchart TD
    subgraph S1 ["1. Sources de données"]
        Mic["🎤 Microphone praticien (Web Audio API)"]
    end

    subgraph S2 ["2. Préparation des données"]
        Downsample["Échantillonnage 16 kHz Mono PCM"]
        Sanitize["Caviardeur PHI (Anonymisation nominative)"]
    end

    subgraph S3 ["3. Composants IA"]
        STTModel["Modèle STT Streaming (AssemblyAI Universal)"]
        LLMModel["Modèle de Langage (Google Gemini 2.5 Flash)"]
    end

    subgraph S4 ["4. Moteur d'inférence & Décision"]
        InfEngine["Classification d'entités, Détection de négation & Résumé"]
    end

    subgraph S5 ["5. Applications & Services"]
        API["Passerelle WebSocket / REST"]
        UI["Interface de dictée & restitution éditoriale"]
    end

    subgraph S6 ["6. Infrastructure"]
        DockerEnv["Conteneurisation Docker / K8s Ready"]
    end

    subgraph S7 ["7. Stockage & Intégration"]
        Storage["Base de données / Google Sheets v4"]
    end

    subgraph S8 ["8. Monitoring & Exploitation"]
        Telemetry["Logs structurés, Latence, Taux d'erreurs"]
    end

    subgraph S9 ["9. Sécurité & Gouvernance"]
        Sec["Protection des clés (.env), Chiffrement TLS, Conformité RGPD"]
    end

    subgraph S10 ["10. Interaction Humaine"]
        HITL["Validation par le médecin (Human-in-the-loop)"]
    end

    Mic --> Downsample --> STTModel --> Sanitize --> InfEngine
    LLMModel <--> InfEngine
    InfEngine --> API --> UI <--> HITL
    InfEngine --> Storage
    DockerEnv -.-> S2 & S4 & S5
    Sec -.-> S2 & S7 & S9
    Telemetry -.-> S4 & S5
```

---

## 3. Application Réflective des Principes SOLID (Chapitre 2 Slides 19-23)

L'architecture logicielle de MedStream AI a été spécialement conçue pour respecter les 5 règles fondamentales de conception orientée objet :

### 1. S — Single Responsibility Principle (Responsabilité Unique)
- `PHISanitizerService` : Ne fait qu'une seule chose — rechercher et caviarder les données nominatives sensibles.
- `GeminiClinicalExtractor` : Ne fait qu'une seule chose — interroger le modèle LLM et convertir la réponse en objet métier.
- `ClinicalPipeline` : Ne fait qu'orchestrer les étapes sans implémenter lui-même la logique bas niveau d'un fournisseur tiers.

### 2. O — Open/Closed Principle (Ouvert/Fermé)
Le système est **ouvert à l'extension** mais **fermé à la modification**. Si l'équipe souhaite ajouter un nouveau modèle d'inférence open-source (ex. `OllamaClinicalExtractor` basé sur Mistral ou Llama), il suffit d'écrire une nouvelle classe implémentant `ClinicalExtractionProvider` :
**Aucune ligne du pipeline d'orchestration (`ClinicalPipeline`) ni de l'API ne nécessite de modification.**

### 3. L — Liskov Substitution Principle (Substitution de Liskov)
Toute implémentation de `ClinicalExtractionProvider` peut remplacer `GeminiClinicalExtractor` sans casser le système, car toutes garantissent le retour d'un objet normalisé `ClinicalExtractionResponse` avec des contrats de données stricts.

### 4. I — Interface Segregation Principle (Ségrégation des Interfaces)
Au lieu de définir une interface géante "tout-en-un" (`IAProcessor` qui forcerait à implémenter `transcribe()`, `extract()`, `save()`, `audit()`), MedStream sépare les contrats en interfaces minimales :
- `TranscriptionProvider`
- `ClinicalExtractionProvider`
- `SanitizerProvider`
- `StorageProvider`

### 5. D — Dependency Inversion Principle (Inversion des Dépendances)
Comme illustré dans la **Slide 23 du cours**, les composants de haut niveau ne doivent pas dépendre directement des implémentations de bas niveau :
- ❌ **Mauvais design** : Le pipeline instancie directement `from google.genai import Client` et s'y couple fortement.
- ✅ **Design MedStream AI** : `ClinicalPipeline` reçoit dans son constructeur une référence abstraite `ClinicalExtractionProvider`. L'implémentation concrète est injectée à l'exécution.

```mermaid
classDiagram
    class ClinicalExtractionProvider {
        <<interface>>
        +extract_entities(session_id, segment_id, text) ClinicalExtractionResponse
    }

    class SanitizerProvider {
        <<interface>>
        +sanitize(text) tuple[str, bool]
    }

    class StorageProvider {
        <<interface>>
        +save_record(data) bool
    }

    class GeminiClinicalExtractor {
        -api_key: str
        -model_name: str
        +extract_entities() ClinicalExtractionResponse
    }

    class OllamaClinicalExtractor {
        -endpoint: str
        +extract_entities() ClinicalExtractionResponse
    }

    class PHISanitizerService {
        +sanitize() tuple[str, bool]
    }

    class ClinicalPipeline {
        -extractor: ClinicalExtractionProvider
        -sanitizer: SanitizerProvider
        -storage: StorageProvider
        +process_segment(session_id, segment_id, text) ClinicalExtractionResponse
    }

    ClinicalExtractionProvider <|.. GeminiClinicalExtractor : Implémente
    ClinicalExtractionProvider <|.. OllamaClinicalExtractor : Implémente (Extension future)
    SanitizerProvider <|.. PHISanitizerService : Implémente
    ClinicalPipeline --> ClinicalExtractionProvider : Dépend de l'abstraction (DIP)
    ClinicalPipeline --> SanitizerProvider : Dépend de l'abstraction (DIP)
    ClinicalPipeline --> StorageProvider : Dépend de l'abstraction (DIP)
```

---

## 4. Stratégie de Branches Git & GitFlow (Chapitre 2 Slide 3)

Pour assurer un travail collaboratif et des déploiements sans régression, le projet adopte **GitFlow** :
- `main` : Branche de production stable, chaque version est étiquetée (`v0.1.0`, `v1.0.0`).
- `develop` : Branche d'intégration des fonctionnalités validées.
- `feature/<nom>` : Branches dédiées pour chaque nouvelle fonctionnalité (ex. `feature/cadrage-architecture`, `feature/pipeline-solid`, `feature/tests-pytest`).
- `release/<version>` : Préparation d'une soutenance ou d'une release.
- Conventions de messages : **Conventional Commits** (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
