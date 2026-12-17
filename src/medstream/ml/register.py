"""Enregistrement automatique du meilleur modèle dans le MLflow Model Registry.

Aligné avec le TP MLflow (Section 11 — Model Registry & Alias `champion`).
"""

import os

import mlflow
from mlflow import MlflowClient

from medstream.ml.train import DEFAULT_EXPERIMENT_NAME
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.ml.register")

REGISTERED_MODEL_NAME = "MedStreamTriageClassifier"


def register_champion_model(
    tracking_uri: str | None = None,
    experiment_name: str = DEFAULT_EXPERIMENT_NAME,
    model_name: str = REGISTERED_MODEL_NAME,
    alias: str = "champion",
) -> str:
    """Sélectionne le meilleur Run terminé et lui attribue l'alias `@champion`."""
    uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    mlflow.set_tracking_uri(uri)

    runs = mlflow.search_runs(
        experiment_names=[experiment_name],
        filter_string="attributes.status = 'FINISHED'",
        order_by=["metrics.f1_macro DESC"],
    )

    if runs.empty:
        raise ValueError(f"Aucun run terminé trouvé dans l'expérience '{experiment_name}'.")

    if "params.complexity" in runs.columns:
        runs = runs.copy()
        runs["complexity_num"] = runs["params.complexity"].astype(int)
        best = runs.sort_values(
            ["metrics.f1_macro", "complexity_num"],
            ascending=[False, True],
        ).iloc[0]
    else:
        best = runs.iloc[0]

    model_uri = str(best["params.model_uri"])
    version = mlflow.register_model(model_uri, model_name)

    client = MlflowClient(tracking_uri=uri)
    client.set_registered_model_alias(model_name, alias, version.version)

    logger.info(
        "Modèle '%s' version %s enregistré avec l'alias '@%s' (F1=%.4f).",
        model_name,
        version.version,
        alias,
        float(best["metrics.f1_macro"]),
    )
    return str(version.version)


if __name__ == "__main__":  # pragma: no cover
    registered_version = register_champion_model()
    print(f"Registered version {registered_version} with alias @champion")
