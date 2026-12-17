"""Tests unitaires du pipeline MLflow (dataset, entraînement, registry, inférence).

Pattern respecté : ARRANGE -> ACT -> ASSERT (Chapitre 3 Slide 17).
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from medstream.ml.dataset import CLASS_LABELS, load_clinical_triage_dataset
from medstream.ml.predict import load_triage_model, predict_triage
from medstream.ml.register import register_champion_model
from medstream.ml.train import build_candidate_pipelines, train_and_track


def test_load_clinical_triage_dataset_stratified():
    """Vérifie le chargement et le découpage stratifié en 3 classes cliniques."""
    # Act
    x_train, x_val, y_train, y_val = load_clinical_triage_dataset(test_size=0.2, random_state=42)

    # Assert
    assert len(x_train) == 96
    assert len(x_val) == 24
    assert set(y_train) == {0, 1, 2}
    assert set(y_val) == {0, 1, 2}
    assert len(CLASS_LABELS) == 3


def test_build_candidate_pipelines_returns_four_candidates():
    """Vérifie que quatre configurations de modèles sont proposées pour comparaison."""
    # Act
    candidates = build_candidate_pipelines()

    # Assert
    assert len(candidates) == 4
    names = [c[0] for c in candidates]
    assert "MultinomialNB-Alpha0.2" in names


def test_train_and_track_and_register_champion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Vérifie l'entraînement MLflow complet, l'enregistrement @champion et l'inférence."""
    # Arrange
    db_path = tmp_path / "test_mlflow.db"
    tracking_uri = f"sqlite:///{db_path.as_posix()}"
    model_path = tmp_path / "model.joblib"
    artifact_dir = tmp_path / "artifacts_tmp"

    # Act — Entraînement & Tracking
    summary = train_and_track(
        tracking_uri=tracking_uri,
        experiment_name="Test-MedStream-Triage",
        min_f1_threshold=0.75,
        model_output_path=str(model_path),
        artifact_dir=str(artifact_dir),
    )

    # Assert — Runs & artefact
    assert len(summary["runs"]) == 4
    assert summary["best_f1_macro"] >= 0.75
    assert model_path.exists()
    assert summary["best_confusion_path"] is not None
    assert Path(summary["best_confusion_path"]).exists()

    # Act — Enregistrement dans le Model Registry
    version = register_champion_model(
        tracking_uri=tracking_uri,
        experiment_name="Test-MedStream-Triage",
        model_name="TestTriageModel",
        alias="champion",
    )
    assert int(version) >= 1

    # Act — Chargement et prédiction depuis le Model Registry (@champion)
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)
    load_triage_model.cache_clear()
    bundle = load_triage_model(
        model_name="TestTriageModel",
        alias="champion",
        fallback_path=str(model_path),
    )
    prediction = predict_triage(
        "Douleur thoracique aiguë constrictive irradiant dans le bras gauche.",
        model_bundle=bundle,
    )

    # Assert
    assert prediction.triage_label in {"ROUTINE", "TREATMENT", "URGENT"}
    assert "models:/TestTriageModel@champion" in prediction.model_source
    assert 0.0 <= prediction.confidence <= 1.0
    load_triage_model.cache_clear()


def test_train_and_track_fails_if_threshold_unattainable(tmp_path: Path):
    """Vérifie le blocage de validation si le seuil F1-macro minimal n'est pas atteint."""
    # Arrange
    db_path = tmp_path / "fail_mlflow.db"
    tracking_uri = f"sqlite:///{db_path.as_posix()}"

    # Act & Assert
    with pytest.raises(ValueError, match="Model validation failed"):
        train_and_track(
            tracking_uri=tracking_uri,
            experiment_name="Test-Fail-Threshold",
            min_f1_threshold=1.01,
            model_output_path=str(tmp_path / "never.joblib"),
            artifact_dir=str(tmp_path / "artifacts_fail"),
        )


def test_register_raises_when_no_runs(tmp_path: Path):
    """Vérifie la levée d'erreur si aucune expérimentation n'existe."""
    # Arrange
    import mlflow

    db_path = tmp_path / "empty_mlflow.db"
    tracking_uri = f"sqlite:///{db_path.as_posix()}"
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("Empty-Exp")

    # Act & Assert
    with pytest.raises(ValueError, match="Aucun run terminé"):
        register_champion_model(tracking_uri=tracking_uri, experiment_name="Empty-Exp")


def test_predict_triage_validation_and_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Vérifie la validation texte vide et le repli quand aucun modèle n'existe."""
    # Arrange
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    load_triage_model.cache_clear()
    mock_model = MagicMock()
    mock_model.predict.return_value = [2]
    mock_model.predict_proba.return_value = [[0.05, 0.10, 0.85]]

    # Act
    pred = predict_triage("Détresse respiratoire aiguë.", model_bundle=(mock_model, "mock"))

    # Assert
    assert pred.triage_label == "URGENT"
    assert pred.confidence == 0.85

    with pytest.raises(ValueError, match="ne peut pas être vide"):
        predict_triage("   ", model_bundle=(mock_model, "mock"))

    with pytest.raises(FileNotFoundError):
        load_triage_model(
            model_name="Missing",
            alias="champion",
            fallback_path=str(tmp_path / "absent.joblib"),
        )
