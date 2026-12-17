"""Package MLOps de classification de triage clinique (MLflow Tracking & Registry)."""

from medstream.ml.dataset import CLASS_LABELS, load_clinical_triage_dataset
from medstream.ml.predict import TriagePrediction, predict_triage
from medstream.ml.register import register_champion_model
from medstream.ml.train import train_and_track

__all__ = [
    "CLASS_LABELS",
    "TriagePrediction",
    "load_clinical_triage_dataset",
    "predict_triage",
    "register_champion_model",
    "train_and_track",
]
