# MedStream AI — Cahier des Charges & Cadrage Métier
## Module : Déploiement des Systèmes Intelligents (2026-2027)
**Enseignant** : M. ESSABBAR DRISS  
**Livrable** : Séance 1 & 2 — Cadrage & Organisation du Projet IA

---

## 1. Contexte & Problématique Métier

### 1.1 Contexte Clinique
Dans la pratique médicale quotidienne (médecine générale, urgences, consultations spécialisées), les praticiens consacrent entre **30 % et 45 % de leur temps de consultation** à la saisie manuelle des observations dans le Dossier Patient Informatisé (DPI). Cette surcharge administrative entraîne :
- Un phénomène de burnout médical accru.
- Une dégradation de la relation médecin-patient (attention focalisée sur l'écran et le clavier plutôt que sur le patient).
- Un risque élevé d'omissions ou d'erreurs de transcription (antécédents oubliés, posologies mal notées, négations mal retranscrites).

### 1.2 Objectif du Système Intelligent
**MedStream AI** est un système intelligent d'assistance à la consultation clinique en temps réel. Il permet au médecin de dicter librement ou de conduire sa consultation pendant que le système :
1. Capture et transcrit le flux audio continu avec une latence quasi-nulle.
2. Extrait et structure instantanément les entités médicales clés (symptômes, pathologies, antécédents, traitements, examens).
3. Détecte formellement les **négations** (*"le patient nie toute douleur abdominale"*) et les **niveaux de certitude** (*confirmé vs suspecté*).
4. Caviarde les données nominatives (PHI) pour respecter les contraintes réglementaires de santé (RGPD / HIPAA).
5. Exporte les observations structurées vers le système d'information de santé.

---

## 2. Caractéristiques du Système Intelligent (ISO/IEC 22989:2022)

Conformément à la norme **ISO/IEC 22989:2022** abordée au cours (Slides 7-9 du Chapitre 1), MedStream AI remplit les critères distinctifs d'un système intelligent :

| Caractéristique | Implémentation dans MedStream AI |
| :--- | :--- |
| **Autonomie** | Traitement continu des flux audio et génération asynchrone des analyses sans intervention manuelle étape par étape. |
| **Adaptabilité** | Capacité à comprendre le langage médical complexe, les variations de vocabulaire clinique, les synonymes et le jargon médical non figé. |
| **Raisonnement** | Analyse sémantique avancée via LLM : discrimination entre une pathologie avérée et une plainte écartée (négation), qualification temporelle (actuel vs antécédent). |
| **Interaction avec l'environnement** | Perception continue de l'environnement sonore (flux microphone Web Audio 16kHz) et action sous forme de données structurées et de notifications d'alerte en direct. |

---

## 3. Cartographie des Parties Prenantes & Acteurs

```mermaid
flowchart LR
    Medecin["👨‍⚕️ Praticien / Médecin"] -->|Voix / Dictée| MedStream["🧠 Système MedStream AI"]
    MedStream -->|Validation (Human-in-the-Loop)| Medecin
    MedStream -->|Export structuré| DPI["🏥 Dossier Patient Informatisé (DPI)"]
    Admin["🛡️ DPO / Responsable Sécurité"] -->|Audit & Gouvernance PHI| MedStream
    Ops["⚙️ Équipe MLOps / DevOps"] -->|Supervision & CI/CD| MedStream
```

- **Utilisateurs finaux (Médecins / Soignants)** : Ont besoin d'une latence imperceptible, d'une ergonomie intuitive et d'un contrôle de validation (*Human-in-the-Loop*).
- **Délégué à la Protection des Données (DPO)** : Exige la non-conservation des données vocales brutes non anonymisées et le caviardage strict des identifiants patients.
- **Équipe Ingénierie / MLOps** : Responsable du monitoring de la dérive des modèles, de la disponibilité du service et du déploiement continu.

---

## 4. Analyse des Données Disponibles (Data Governance)

| Flux de données | Format & Fréquence | Contraintes de qualité & Confidentialité |
| :--- | :--- | :--- |
| **Audio entrant** | Flux binaire PCM linéaire mono, 16 000 Hz, tranches de 100 ms | Bruit ambiant, variations d'accent, débit de parole variable. Donnée hautement sensible. |
| **Transcription brute** | Texte streaming (hypothèses partielles puis tours de parole finalisés) | Ponctuation automatique, respect des termes pharmacologiques. |
| **Entités extraites** | Objets JSON validés par schémas Pydantic | Rigueur taxonomique : `CONDITION`, `MEDICATION`, `ANATOMY`, `TEST_PROCEDURE`, `PHI`. |
| **Métadonnées de session** | UUIDv4, timestamps UTC, compteurs incrémentaux | Traçabilité et idempotence pour éviter les doublons en base. |

---

## 5. Les 7 Grandes Familles de Défis du Déploiement IA (Chapitre 1 Slide 17)

MedStream AI répond précisément aux 7 défis majeurs identifiés dans le cours :

```mermaid
mindmap
  root((Défis du Déploiement IA))
    1. Données
      Qualité audio & bruit ambiant
      Données cliniques non structurées
      Gouvernance et traçabilité
    2. IA et Modèle
      Hallucinations potentielles du LLM
      Interprétation critique de la négation
      Dérive sémantique du modèle
    3. Qualité Logicielle
      Respect PEP 8 et principes SOLID
      Typage strict Pydantic v2
      Tests unitaires et couverture
    4. Application et Intégration
      Latence streaming sous la seconde
      Protocole WebSocket bidirectionnel
      Résilience face aux coupures réseau
    5. Infrastructure et Scalabilité
      Gestion concurrente des sessions audio
      Optimisation de la bande passante
      Conteneurisation légère
    6. Sécurité et Gouvernance
      Caviardage automatique PHI
      Conformité RGPD et secret médical
      Principe du moindre privilège
    7. Exploitation et Maintenance
      Suivi des coûts et latence d'API
      Journalisation centralisée structurée
      Versioning du prompt et des schémas
```

---

## 6. Exigences Qualité selon ISO/IEC 25059:2023 (Chapitre 2 Slide 11)

Le système est conçu en alignement direct avec les critères de la norme internationale **ISO/IEC 25059:2023** :

1. **Adéquation fonctionnelle** : Extraction fidèle des entités médicales sans injection d'éléments absents du texte oral (*Faithfulness*).
2. **Efficience de la performance** : Inférence streaming avec réponse partielle < 300 ms et analyse structurée < 1,5 s par segment.
3. **Fiabilité** : Mécanisme d'Exponential Backoff avec reprise automatique en cas de rupture réseau temporaire.
4. **Sécurité** : Chiffrement des flux (TLS/WSS), anonymisation en amont de toute transmission vers des tiers, et séparation stricte des clés secrètes.
5. **Maintenabilité** : Architecture découplée en couches (Clean Architecture + SOLID) permettant de remplacer le fournisseur STT ou LLM par simple injection de dépendances.
