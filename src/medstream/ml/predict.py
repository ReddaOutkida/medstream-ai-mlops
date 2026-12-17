"""Inférence de triage clinique à partir du MLflow Model Registry ou d'un artefact local.

Aligné avec le TP MLflow (Section 12 — Inférence via `models:/...@champion`).
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
from pydantic import BaseModel, Field

from medstream.ml.dataset import CLASS_LABELS
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.ml.predict")
REGISTERED_MODEL_NAME = "MedStreamTriageClassifier"


class TriagePrediction(BaseModel):
    """Résultat typé de prédiction de triage clinique."""

    transcript: str
    triage_class_id: int
    triage_label: str
    confidence: float = Field(ge=0.0, le=1.0)
    model_source: str


@lru_cache
def load_triage_model(
    model_name: str = REGISTERED_MODEL_NAME,
    alias: str = "champion",
    fallback_path: str = "model.joblib",
) -> tuple[Any, str]:
    """Charge le modèle `@champion` depuis MLflow Registry avec repli sur `model.joblib`."""
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI")
    if tracking_uri:
        try:
            import mlflow
            import mlflow.sklearn

            mlflow.set_tracking_uri(tracking_uri)
            uri = f"models:/{model_name}@{alias}"
            model = mlflow.sklearn.load_model(uri)
            logger.info("Modèle chargé depuis MLflow Registry : %s", uri)
            return model, uri
        except Exception as exc:
            logger.warning("Chargement MLflow Registry indisponible (%s), repli local.", exc)

    local_file = Path(fallback_path)
    if local_file.exists():
        model = joblib.load(local_file)
        logger.info("Modèle chargé depuis l'artefact local : %s", local_file)
        return model, str(local_file)

    raise FileNotFoundError(
        "Aucun modèle de triage disponible (ni MLflow @champion ni model.joblib)."
    )


def predict_triage(text: str, model_bundle: tuple[Any, str] | None = None) -> TriagePrediction:
    """Prédit le niveau de triage clinique (`ROUTINE`, `TREATMENT`, `URGENT`)."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Le texte clinique à classifier ne peut pas être vide.")

    model, source = model_bundle or load_triage_model()
    pred_id = int(model.predict([cleaned])[0])

    confidence = 1.0
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba([cleaned])[0]
        confidence = float(max(probs))

    label = CLASS_LABELS.get(pred_id, "UNKNOWN")
    return TriagePrediction(
        transcript=cleaned,
        triage_class_id=pred_id,
        triage_label=label,
        confidence=round(confidence, 4),
        model_source=source,
    )
