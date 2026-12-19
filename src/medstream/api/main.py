"""API d'inférence REST FastAPI pour MedStream AI.

Conforme aux chapitres 5 et 9 du cours & au TP Intégrateur :
- Exposition du système intelligent via FastAPI + OpenAPI/Swagger (`/docs`).
- Validation stricte des requêtes et réponses avec Pydantic v2.
- Instrumentation Prometheus native (`/metrics`) et métriques métier cliniques.
- Respect du principe DIP : l'API dépend uniquement de `ClinicalPipeline` et des abstractions.
"""

import asyncio
import json
import threading
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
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
from medstream.services.google_sheets import GoogleSheetsService
from medstream.services.local_extractor import LocalClinicalExtractor
from medstream.services.pipeline import ClinicalPipeline
from medstream.services.sanitizer import PHISanitizerService
from medstream.services.session_manager import SessionState, UserSession, session_manager
from medstream.services.transcription import TranscriptionService, make_threadsafe_emitter
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.api")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEMPLATES_DIR = PROJECT_ROOT / "templates"
STATIC_DIR = PROJECT_ROOT / "static"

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


@lru_cache
def get_sheets_service() -> GoogleSheetsService:
    """Fournit une instance mise en cache du service Google Sheets."""
    return GoogleSheetsService()


def _record_clinical_metrics(
    pipeline: ClinicalPipeline, result: ClinicalExtractionResponse
) -> None:
    """Incrémente les compteurs Prometheus métier après analyse d'un segment."""
    extractor_name = type(pipeline.extractor).__name__
    CLINICAL_ANALYSES_TOTAL.labels(
        extractor_mode=extractor_name,
        phi_detected=str(result.phi_detected).lower(),
    ).inc()

    for entity in result.entities:
        EXTRACTED_ENTITIES_TOTAL.labels(entity_type=entity.entity_type.value).inc()


def _classify_segment_safe(text: str) -> dict[str, Any] | None:
    """Exécute la classification MLflow @champion sans bloquer si le modèle est absent."""
    try:
        bundle = load_triage_model()
        prediction = predict_triage(text, model_bundle=bundle)
        TRIAGE_PREDICTIONS_TOTAL.labels(triage_label=prediction.triage_label).inc()
        return prediction.model_dump()
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("Erreur classification triage temps réel : %s", exc)
        return None


def _run_export_task(
    session: UserSession,
    segment_id: str,
    extraction: ClinicalExtractionResponse,
    emit: Any,
    sheets_service: GoogleSheetsService,
    force_retry: bool = False,
) -> None:
    """Persiste un segment analysé dans Google Sheets et notifie le client WebSocket."""
    try:
        res = sheets_service.append_analysis_record(extraction, force_retry=force_retry)
        emit(
            "export_status",
            {
                "session_id": session.session_id,
                "segment_id": segment_id,
                "status": res.get("status", "SUCCESS"),
                "record_id": res.get("record_id"),
                "error": None,
            },
        )
    except Exception as exc:
        logger.error("Échec d'export Google Sheets : %s", exc)
        emit(
            "export_status",
            {
                "session_id": session.session_id,
                "segment_id": segment_id,
                "status": "FAILED",
                "record_id": None,
                "error": str(exc),
            },
        )


def _process_realtime_segment(
    session: UserSession,
    segment_id: str,
    text: str,
    emit: Any,
    pipeline: ClinicalPipeline,
    sheets_service: GoogleSheetsService,
) -> None:
    """Analyse clinique, classification triage et export Sheets d'un segment dicté."""
    try:
        emit("analysis_started", {"session_id": session.session_id, "segment_id": segment_id})
        result = pipeline.process_segment(
            session_id=session.session_id,
            segment_id=segment_id,
            raw_transcript=text,
        )
        _record_clinical_metrics(pipeline, result)
        triage_data = _classify_segment_safe(result.source_text)
        session.extractions[segment_id] = result

        emit(
            "analysis_completed",
            {
                "session_id": session.session_id,
                "segment_id": segment_id,
                "data": result.model_dump(),
                "triage": triage_data,
            },
        )

        threading.Thread(
            target=_run_export_task,
            args=(session, segment_id, result, emit, sheets_service, False),
            daemon=True,
        ).start()
    except Exception as exc:
        logger.error("Échec d'analyse temps réel : %s", exc)
        emit(
            "analysis_failed",
            {
                "session_id": session.session_id,
                "segment_id": segment_id,
                "error": str(exc),
            },
        )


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

    _record_clinical_metrics(pipeline, result)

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

    if STATIC_DIR.is_dir():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", tags=["Statut"], response_model=None)
    def home(request: Request) -> HTMLResponse | JSONResponse:
        """Sert l'interface web pour les navigateurs ou les métadonnées JSON pour les clients API."""
        accept = request.headers.get("accept", "")
        index_file = TEMPLATES_DIR / "index.html"
        if "text/html" in accept and index_file.is_file():
            return HTMLResponse(index_file.read_text(encoding="utf-8"))
        return JSONResponse(
            {
                "service": "MedStream AI",
                "version": __version__,
                "status": "operational",
                "ui": "/ui",
                "docs": "/docs",
            }
        )

    @application.get("/ui", tags=["Interface Web"], response_class=HTMLResponse)
    def ui_page() -> HTMLResponse:
        """Sert l'interface complète de dictée clinique temps réel et export Google Sheets."""
        index_file = TEMPLATES_DIR / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="Interface Web introuvable.")
        return HTMLResponse(index_file.read_text(encoding="utf-8"))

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

    @application.websocket("/ws/transcription")
    async def transcription_websocket(websocket: WebSocket) -> None:
        """Gère le streaming audio PCM16 temps réel, l'analyse clinique et l'export Sheets."""
        await websocket.accept()
        loop = asyncio.get_running_loop()
        client_sid = str(uuid.uuid4())
        session = session_manager.get_or_create_session(client_sid)
        emit = make_threadsafe_emitter(websocket, loop)
        pipeline = get_pipeline()
        sheets_service = get_sheets_service()

        def on_final_segment(sess: UserSession, segment_id: str, text: str) -> None:
            threading.Thread(
                target=_process_realtime_segment,
                args=(sess, segment_id, text, emit, pipeline, sheets_service),
                daemon=True,
            ).start()

        transcription_service = TranscriptionService(emit, on_final_segment=on_final_segment)

        await websocket.send_json(
            {
                "event": "connection_status",
                "data": {
                    "status": "connected",
                    "client_sid": client_sid,
                    "session_id": session.session_id,
                },
            }
        )

        try:
            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    break

                raw_bytes = message.get("bytes")
                if raw_bytes is not None:
                    transcription_service.stream_audio(session, raw_bytes)
                    continue

                raw_text = message.get("text")
                if raw_text is None:
                    continue

                try:
                    packet = json.loads(raw_text)
                except json.JSONDecodeError:
                    continue

                event_name = packet.get("event")
                data = packet.get("data") or {}

                if event_name == "start_transcription":
                    if session.state in (SessionState.RECORDING, SessionState.CONNECTING):
                        emit(
                            "application_error",
                            {
                                "code": "ALREADY_RECORDING",
                                "message": "Transcription is already in progress.",
                            },
                        )
                    else:
                        threading.Thread(
                            target=transcription_service.start_session,
                            args=(session,),
                            daemon=True,
                        ).start()
                elif event_name == "stop_transcription":
                    threading.Thread(
                        target=transcription_service.stop_session,
                        args=(session,),
                        daemon=True,
                    ).start()
                elif event_name == "new_session":
                    if session.state in (SessionState.RECORDING, SessionState.CONNECTING):
                        transcription_service.stop_session(session)
                    session = session_manager.create_new_session(client_sid)
                    emit(
                        "session_created",
                        {"session_id": session.session_id, "status": "ready"},
                    )
                elif event_name == "retry_export":
                    segment_id = data.get("segment_id")
                    if not segment_id or segment_id not in session.extractions:
                        emit(
                            "application_error",
                            {
                                "code": "EXTRACTION_NOT_FOUND",
                                "message": "Extraction record was not found.",
                            },
                        )
                    else:
                        extraction = session.extractions[segment_id]
                        threading.Thread(
                            target=_run_export_task,
                            args=(session, segment_id, extraction, emit, sheets_service, True),
                            daemon=True,
                        ).start()
        except WebSocketDisconnect:
            logger.info("Client WebSocket déconnecté")
        finally:
            transcription_service.stop_session(session)
            session_manager.remove_session(client_sid)

    return application


app = create_app()
