"""API d'inférence REST FastAPI pour MedStream AI.

Conforme aux chapitres 5 et 9 du cours & au TP Intégrateur :
- Exposition du système intelligent via FastAPI + OpenAPI/Swagger (`/docs`).
- Validation stricte des requêtes et réponses avec Pydantic v2.
- Instrumentation Prometheus native (`/metrics`) et métriques métier cliniques.
- Respect du principe DIP : l'API dépend uniquement de `ClinicalPipeline` et des abstractions.
"""

from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, status
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

from medstream import __version__
from medstream.core.config import Settings, get_settings
from medstream.core.exceptions import LLMExtractionError
from medstream.core.interfaces import ClinicalExtractionProvider
from medstream.ml.predict import TriagePrediction, load_triage_model, predict_triage
from medstream.schemas.clinical import ClinicalExtractionResponse
from medstream.services.extractor import GeminiClinicalExtractor
from medstream.services.local_extractor import LocalClinicalExtractor
from medstream.services.pipeline import ClinicalPipeline
from medstream.services.sanitizer import PHISanitizerService
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.api")

# Métriques Prometheus métier (alignées avec TP Intégrateur Partie 3 & 9)
CLINICAL_ANALYSES_TOTAL = Counter(
    "medstream_analyses_total",
    "Nombre total d'analyses cliniques traitées",
    ["extractor_mode", "phi_detected"],
)

EXTRACTED_ENTITIES_TOTAL = Counter(
    "medstream_entities_total",
    "Nombre total d'entités médicales extraites par catégorie",
    ["entity_type"],
)

TRIAGE_PREDICTIONS_TOTAL = Counter(
    "medstream_triage_predictions_total",
    "Nombre total de prédictions de triage clinique par classe",
    ["triage_label"],
)


class TriageRequest(BaseModel):
    """Contrat d'entrée pour le classifieur ML de triage clinique."""

    transcript: str = Field(
        ...,
        min_length=1,
        description="Segment clinique à classifier (ROUTINE, TREATMENT ou URGENT)",
    )


class ClinicalAnalysisRequest(BaseModel):
    """Contrat d'entrée pour l'analyse d'un segment de dictée clinique."""

    session_id: str = Field(
        default="default-session",
        min_length=1,
        description="Identifiant unique de la consultation / session",
    )
    segment_id: str = Field(
        default="seg-1",
        min_length=1,
        description="Identifiant monotone du segment de parole",
    )
    transcript: str = Field(
        ...,
        min_length=1,
        description="Texte transcrit de la dictée médicale à analyser",
    )


class HealthResponse(BaseModel):
    """Réponse structurée de l'endpoint de santé."""

    status: str
    version: str
    extractor: str
    phi_redaction_enabled: bool


def _build_extractor(settings: Settings) -> ClinicalExtractionProvider:
    """Sélectionne l'extracteur clinique selon la configuration (DIP/OCP)."""
    mode = settings.extractor_mode.lower()
    if mode == "gemini" or (mode == "auto" and settings.gemini_api_key.strip()):
        logger.info("Initialisation de GeminiClinicalExtractor (%s)", settings.gemini_model)
        return GeminiClinicalExtractor(
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
        )
    logger.info("Initialisation de LocalClinicalExtractor (mode=%s)", mode)
    return LocalClinicalExtractor()


@lru_cache
def get_pipeline() -> ClinicalPipeline:
    """Fournit une instance mise en cache du pipeline clinique."""
    settings = get_settings()
    extractor = _build_extractor(settings)
    sanitizer = PHISanitizerService()
    return ClinicalPipeline(extractor=extractor, sanitizer=sanitizer)


def _execute_analysis(
    payload: ClinicalAnalysisRequest,
    pipeline: ClinicalPipeline,
) -> ClinicalExtractionResponse:
    """Logique partagée d'analyse clinique et mise à jour des métriques Prometheus."""
    cleaned_transcript = payload.transcript.strip()
    if not cleaned_transcript:
        raise HTTPException(
            status_code=422,
            detail="Le champ 'transcript' ne peut pas être vide.",
        )

    try:
        result = pipeline.process_segment(
            session_id=payload.session_id,
            segment_id=payload.segment_id,
            raw_transcript=cleaned_transcript,
        )
    except LLMExtractionError as exc:
        logger.error("Erreur d'extraction LLM sur segment %s : %s", payload.segment_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Échec du moteur d'extraction clinique : {exc}",
        ) from exc

    extractor_name = type(pipeline.extractor).__name__
    CLINICAL_ANALYSES_TOTAL.labels(
        extractor_mode=extractor_name,
        phi_detected=str(result.phi_detected).lower(),
    ).inc()

    for entity in result.entities:
        EXTRACTED_ENTITIES_TOTAL.labels(entity_type=entity.entity_type.value).inc()

    return result


def create_app() -> FastAPI:
    """Factory de l'application FastAPI avec instrumentation Prometheus."""
    application = FastAPI(
        title="MedStream AI — Clinical Inference API",
        description=(
            "API REST d'extraction d'entités cliniques structurées et de caviardage PHI "
            "pour le projet fil rouge MLOps/LLMOps."
        ),
        version=__version__,
    )

    Instrumentator().instrument(application).expose(application)

    @application.get("/", tags=["Statut"])
    def home() -> dict[str, str]:
        """Point d'entrée racine de l'API."""
        return {
            "service": "MedStream AI",
            "version": __version__,
            "status": "operational",
            "docs": "/docs",
        }

    @application.get("/health", response_model=HealthResponse, tags=["Statut"])
    def health(pipeline: ClinicalPipeline = Depends(get_pipeline)) -> HealthResponse:
        """Vérifie la disponibilité du service et du pipeline d'inférence."""
        settings = get_settings()
        return HealthResponse(
            status="UP",
            version=__version__,
            extractor=type(pipeline.extractor).__name__,
            phi_redaction_enabled=settings.enable_phi_redaction,
        )

    @application.post(
        "/analyze",
        response_model=ClinicalExtractionResponse,
        tags=["Inférence Clinique"],
        summary="Analyser un segment de transcription clinique",
    )
    def analyze_segment(
        payload: ClinicalAnalysisRequest,
        pipeline: ClinicalPipeline = Depends(get_pipeline),
    ) -> ClinicalExtractionResponse:
        """Extrait les entités médicales, détecte les négations et caviarde les PHI."""
        return _execute_analysis(payload, pipeline)

    @application.post(
        "/predict",
        response_model=ClinicalExtractionResponse,
        tags=["Inférence Clinique"],
        summary="Alias standard MLOps pour l'analyse clinique",
    )
    def predict_segment(
        payload: ClinicalAnalysisRequest,
        pipeline: ClinicalPipeline = Depends(get_pipeline),
    ) -> ClinicalExtractionResponse:
        """Endpoint compatible avec les plans de test JMeter et conventions du TP."""
        return _execute_analysis(payload, pipeline)

    @application.post(
        "/triage",
        response_model=TriagePrediction,
        tags=["Classification Triage MLflow"],
        summary="Classifier le niveau d'urgence clinique (modèle @champion)",
    )
    def triage_segment(payload: TriageRequest) -> TriagePrediction:
        """Prédit le niveau de triage (`ROUTINE`, `TREATMENT`, `URGENT`) via le modèle champion."""
        cleaned = payload.transcript.strip()
        if not cleaned:
            raise HTTPException(
                status_code=422,
                detail="Le champ 'transcript' ne peut pas être vide.",
            )
        try:
            bundle = load_triage_model()
            prediction = predict_triage(cleaned, model_bundle=bundle)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        TRIAGE_PREDICTIONS_TOTAL.labels(triage_label=prediction.triage_label).inc()
        return prediction

    return application


app = create_app()
