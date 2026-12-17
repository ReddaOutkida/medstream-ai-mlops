"""Script d'entraînement automatique et de suivi MLflow pour le triage clinique.

Aligné avec le TP MLflow (Sections 8 & 10) et le TP Intégrateur (Partie 2) :
- Compare plusieurs modèles et configurations d'hyperparamètres.
- Trace les paramètres, métriques (`accuracy`, `f1_macro`), matrice de confusion
  et signature de modèle dans MLflow.
- Valide le seuil minimal de performance avant d'exporter `model.joblib`.
"""

import os
from pathlib import Path
from typing import Any

import joblib
import matplotlib
import mlflow
import mlflow.sklearn
from mlflow.models import infer_signature
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import ConfusionMatrixDisplay, accuracy_score, f1_score
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from medstream.ml.dataset import CLASS_LABELS, load_clinical_triage_dataset
from medstream.utils.logger import setup_logger

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

logger = setup_logger("medstream.ml.train")

DEFAULT_EXPERIMENT_NAME = "MedStream-Clinical-Triage"


def _make_clinical_features(max_word_features: int = 2000) -> FeatureUnion:
    """Combine n-grammes de mots et de sous-mots pour généraliser sur le lexique médical."""
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    strip_accents="unicode",
                    sublinear_tf=True,
                    max_features=max_word_features,
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    max_features=3000,
                ),
            ),
        ]
    )


def build_candidate_pipelines(random_state: int = 42) -> list[tuple[str, dict[str, Any], Pipeline]]:
    """Définit les candidats modèles/hyperparamètres à comparer dans MLflow."""
    return [
        (
            "LogReg-WordChar",
            {
                "model_type": "LogisticRegression",
                "ngram_max": 2,
                "char_ngrams": "3-5",
                "complexity": 1,
            },
            Pipeline(
                [
                    ("features", _make_clinical_features(2000)),
                    ("clf", LogisticRegression(max_iter=1000, random_state=random_state)),
                ]
            ),
        ),
        (
            "MultinomialNB-Alpha0.2",
            {"model_type": "MultinomialNB", "alpha": 0.2, "ngram_max": 2, "complexity": 2},
            Pipeline(
                [
                    ("features", _make_clinical_features(2000)),
                    ("clf", MultinomialNB(alpha=0.2)),
                ]
            ),
        ),
        (
            "RF-50-8",
            {
                "model_type": "RandomForest",
                "n_estimators": 50,
                "max_depth": 8,
                "ngram_max": 2,
                "complexity": 3,
            },
            Pipeline(
                [
                    ("features", _make_clinical_features(1500)),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=50, max_depth=8, random_state=random_state
                        ),
                    ),
                ]
            ),
        ),
        (
            "RF-120-16",
            {
                "model_type": "RandomForest",
                "n_estimators": 120,
                "max_depth": 16,
                "ngram_max": 2,
                "complexity": 4,
            },
            Pipeline(
                [
                    ("features", _make_clinical_features(2000)),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=120, max_depth=16, random_state=random_state
                        ),
                    ),
                ]
            ),
        ),
    ]


def train_and_track(
    tracking_uri: str | None = None,
    experiment_name: str = DEFAULT_EXPERIMENT_NAME,
    min_f1_threshold: float = 0.85,
    model_output_path: str = "model.joblib",
    artifact_dir: str = "artifacts_tmp",
) -> dict[str, Any]:
    """Entraîne les candidats, enregistre dans MLflow et exporte le meilleur modèle."""
    uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment(experiment_name)

    x_train, x_val, y_train, y_val = load_clinical_triage_dataset(test_size=0.25, random_state=42)
    candidates = build_candidate_pipelines(random_state=42)

    tmp_dir = Path(artifact_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    best_score = -1.0
    best_complexity = 999
    best_model: Pipeline | None = None
    best_name = ""
    best_confusion_path: Path | None = None
    run_summaries: list[dict[str, Any]] = []

    for run_name, params, pipeline in candidates:
        with mlflow.start_run(run_name=run_name) as run:
            pipeline.fit(x_train, y_train)
            preds = pipeline.predict(x_val)

            acc = float(accuracy_score(y_val, preds))
            f1 = float(f1_score(y_val, preds, average="macro"))

            mlflow.log_params(params)
            mlflow.log_metrics({"accuracy": acc, "f1_macro": f1})

            cm_path = tmp_dir / f"confusion_{run_name}.png"
            fig, ax = plt.subplots(figsize=(5.5, 4.5))
            ConfusionMatrixDisplay.from_predictions(
                y_val,
                preds,
                display_labels=[CLASS_LABELS[i] for i in sorted(CLASS_LABELS)],
                cmap="Blues",
                ax=ax,
            )
            ax.set_title(f"Matrice de confusion - {run_name} (F1={f1:.3f})")
            fig.tight_layout()
            fig.savefig(cm_path, dpi=150)
            plt.close(fig)

            mlflow.log_artifact(str(cm_path))

            signature = infer_signature(x_train[:5], pipeline.predict(x_train[:5]))
            model_info = mlflow.sklearn.log_model(
                pipeline,
                name="model",
                signature=signature,
                serialization_format="cloudpickle",
                pip_requirements=["scikit-learn", "joblib", "numpy"],
            )
            mlflow.log_param("model_uri", model_info.model_uri)

            logger.info("Run %s terminé : accuracy=%.4f, f1_macro=%.4f", run_name, acc, f1)
            run_summaries.append(
                {
                    "run_id": run.info.run_id,
                    "run_name": run_name,
                    "accuracy": acc,
                    "f1_macro": f1,
                    "model_uri": model_info.model_uri,
                    **params,
                }
            )

            complexity = int(params["complexity"])
            if f1 > best_score or (f1 == best_score and complexity < best_complexity):
                best_score = f1
                best_complexity = complexity
                best_model = pipeline
                best_name = run_name
                best_confusion_path = cm_path

    if best_model is None or best_score < min_f1_threshold:
        raise ValueError(
            f"Model validation failed: best f1_macro={best_score:.4f} < {min_f1_threshold}"
        )

    joblib.dump(best_model, model_output_path)
    logger.info(
        "Meilleur modèle sélectionné : %s (F1=%.4f) -> %s", best_name, best_score, model_output_path
    )

    return {
        "best_name": best_name,
        "best_f1_macro": best_score,
        "model_path": model_output_path,
        "best_confusion_path": str(best_confusion_path) if best_confusion_path else None,
        "runs": run_summaries,
    }


if __name__ == "__main__":  # pragma: no cover
    summary = train_and_track()
    print(f"Best model: {summary['best_name']} (F1-macro: {summary['best_f1_macro']:.4f})")
