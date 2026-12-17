"""Tests unitaires et d'intégration de l'API FastAPI MedStream AI.

Couvre les exigences du TP SonarQube + Pytest & TP Intégrateur :
- Cas normaux (`/`, `/health`, `/analyze`, `/predict`, `/metrics`, `/docs`)
- Cas limites (texte blanchi, négation clinique, PHI détecté)
- Entrées invalides (erreur HTTP 422)
- Gestion d'erreurs moteur LLM (HTTP 502) avec `MagicMock` / `dependency_overrides`
"""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from medstream.api.main import app, get_pipeline
from medstream.core.exceptions import LLMExtractionError
from medstream.core.interfaces import ClinicalExtractionProvider
from medstream.services.pipeline import ClinicalPipeline
from medstream.services.sanitizer import PHISanitizerService

client = TestClient(app)


def test_home_endpoint():
    """Vérifie le point d'entrée racine de l'API."""
    # Act
    response = client.get("/")

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "MedStream AI"
    assert body["status"] == "operational"


def test_health_endpoint():
    """Vérifie la disponibilité du service et de son extracteur."""
    # Act
    response = client.get("/health")

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "UP"
    assert body["phi_redaction_enabled"] is True


def test_metrics_endpoint_exposed():
    """Vérifie l'exposition de l'endpoint Prometheus `/metrics`."""
    # Act
    response = client.get("/metrics")

    # Assert
    assert response.status_code == 200
    assert "http_requests_total" in response.text or "python_info" in response.text


def test_docs_swagger_accessible():
    """Vérifie l'accessibilité de la documentation OpenAPI/Swagger."""
    # Act
    response = client.get("/docs")

    # Assert
    assert response.status_code == 200


def test_analyze_endpoint_clinical_entities_and_negation():
    """Vérifie l'extraction clinique complète via POST /analyze (cas normal + négation)."""
    # Arrange
    payload = {
        "session_id": "sess-api-01",
        "segment_id": "sess-api-01-seg-1",
        "transcript": (
            "Patient présente une fièvre et une otite. "
            "Pas de douleur thoracique. Prescription amoxicilline 500mg."
        ),
    }

    # Act
    response = client.post("/analyze", json=payload)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == "sess-api-01"
    assert data["phi_detected"] is False
    entity_texts = {e["text"] for e in data["entities"]}
    assert "fièvre" in entity_texts
    assert "douleur thoracique" in entity_texts
    chest_pain = next(e for e in data["entities"] if e["text"] == "douleur thoracique")
    assert chest_pain["negation_status"] == "NEGATED"
    assert chest_pain["certainty"] == "RULED_OUT"


def test_predict_alias_with_phi_redaction():
    """Vérifie l'endpoint /predict et la détection PHI en bout en bout."""
    # Arrange
    payload = {
        "session_id": "sess-api-02",
        "segment_id": "sess-api-02-seg-1",
        "transcript": "Contacter dr.test@clinique.fr pour résultat scanner thorax.",
    }

    # Act
    response = client.post("/predict", json=payload)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["phi_detected"] is True
    assert "dr.test@clinique.fr" not in data["source_text"]
    assert "[EMAIL_CAVIARDÉ]" in data["source_text"]


def test_analyze_invalid_payload_returns_422():
    """Vérifie que Pydantic rejette les requêtes incomplètes avec HTTP 422."""
    # Act
    response = client.post("/analyze", json={})

    # Assert
    assert response.status_code == 422


def test_analyze_whitespace_transcript_returns_422():
    """Vérifie qu'une transcription uniquement composée d'espaces est rejetée (422)."""
    # Arrange
    payload = {
        "session_id": "sess-api-03",
        "segment_id": "seg-1",
        "transcript": "    ",
    }

    # Act
    response = client.post("/analyze", json=payload)

    # Assert
    assert response.status_code == 422


def test_analyze_handles_llm_extraction_error_as_502():
    """Vérifie le retour HTTP 502 si le moteur d'extraction échoue."""
    # Arrange
    failing_extractor = MagicMock(spec=ClinicalExtractionProvider)
    failing_extractor.extract_entities.side_effect = LLMExtractionError("Timeout API")
    failing_pipeline = ClinicalPipeline(
        extractor=failing_extractor,
        sanitizer=PHISanitizerService(),
    )
    app.dependency_overrides[get_pipeline] = lambda: failing_pipeline

    try:
        # Act
        response = client.post(
            "/analyze",
            json={
                "session_id": "sess-err",
                "segment_id": "seg-1",
                "transcript": "Fièvre persistante depuis 2 jours.",
            },
        )

        # Assert
        assert response.status_code == 502
        assert "Timeout API" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_triage_endpoint_success_with_mocked_model():
    """Vérifie la classification de triage via POST /triage."""
    # Arrange
    mock_model = MagicMock()
    mock_model.predict.return_value = [2]
    mock_model.predict_proba.return_value = [[0.02, 0.08, 0.90]]

    with patch(
        "medstream.api.main.load_triage_model", return_value=(mock_model, "mock://champion")
    ):
        # Act
        response = client.post(
            "/triage",
            json={"transcript": "Douleur thoracique aiguë avec dyspnée."},
        )

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["triage_label"] == "URGENT"
    assert body["confidence"] == 0.9
    assert body["model_source"] == "mock://champion"


def test_triage_endpoint_whitespace_returns_422():
    """Vérifie le rejet HTTP 422 si le texte de triage est vide."""
    # Act
    response = client.post("/triage", json={"transcript": "   "})

    # Assert
    assert response.status_code == 422


def test_triage_endpoint_missing_model_returns_503():
    """Vérifie le retour HTTP 503 si aucun modèle entraîné n'est disponible."""
    # Arrange
    with patch(
        "medstream.api.main.load_triage_model",
        side_effect=FileNotFoundError("Aucun modèle disponible"),
    ):
        # Act
        response = client.post("/triage", json={"transcript": "Fièvre modérée."})

    # Assert
    assert response.status_code == 503
