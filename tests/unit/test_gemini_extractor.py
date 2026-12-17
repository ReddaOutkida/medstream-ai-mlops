"""Tests unitaires pour GeminiClinicalExtractor avec client simulé (Mocks)."""

from unittest.mock import MagicMock, patch

import pytest

from medstream.core.exceptions import LLMExtractionError
from medstream.schemas.clinical import (
    ClinicalEntity,
    EntityType,
    GeminiExtractionPayload,
)
from medstream.services.extractor import GeminiClinicalExtractor


def test_gemini_extractor_empty_transcript():
    """Vérifie le court-circuit sans appel API pour un texte vide."""
    # Arrange
    extractor = GeminiClinicalExtractor(api_key="fake-key")

    # Act
    result = extractor.extract_entities("s1", "seg-0", "  ")

    # Assert
    assert result.entities == []
    assert "vide" in result.summary.lower()


def test_gemini_extractor_missing_api_key_raises():
    """Vérifie qu'une erreur explicite est levée si la clé Gemini est absente."""
    # Arrange
    extractor = GeminiClinicalExtractor(api_key=None)

    # Act & Assert
    with pytest.raises(LLMExtractionError):
        extractor.extract_entities("s1", "seg-1", "Fièvre élevée", max_retries=1)


def test_gemini_extractor_success_with_mocked_client():
    """Vérifie le parsing structuré d'une réponse Gemini simulée."""
    # Arrange
    mock_client = MagicMock()
    expected_payload = GeminiExtractionPayload(
        entities=[
            ClinicalEntity(
                entity_type=EntityType.CONDITION,
                text="migraine",
                evidence_text="Le patient souffre de migraine.",
            )
        ],
        summary="Migraine identifiée.",
        phi_detected=False,
    )
    mock_response = MagicMock()
    mock_response.parsed = expected_payload
    mock_client.models.generate_content.return_value = mock_response

    extractor = GeminiClinicalExtractor(api_key="fake-key", client=mock_client)

    # Act
    result = extractor.extract_entities("s1", "seg-1", "Le patient souffre de migraine.")

    # Assert
    assert len(result.entities) == 1
    assert result.entities[0].text == "migraine"
    assert result.summary == "Migraine identifiée."


def test_gemini_extractor_fallback_on_invalid_parsed_payload():
    """Vérifie le repli sûr si Gemini renvoie un objet non conforme."""
    # Arrange
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.parsed = None
    mock_client.models.generate_content.return_value = mock_response

    extractor = GeminiClinicalExtractor(api_key="fake-key", client=mock_client)

    # Act
    result = extractor.extract_entities("s1", "seg-1", "Observation courte.")

    # Assert
    assert result.entities == []
    assert "sans schéma valide" in result.summary


def test_gemini_extractor_retries_then_raises_on_persistent_error():
    """Vérifie le backoff et la levée d'exception après épuisement des tentatives."""
    # Arrange
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("Service indisponible")
    extractor = GeminiClinicalExtractor(api_key="fake-key", client=mock_client)

    # Act & Assert
    with patch("medstream.services.extractor.time.sleep") as mock_sleep:
        with pytest.raises(LLMExtractionError, match="Service indisponible"):
            extractor.extract_entities("s1", "seg-1", "Toux sèche.", max_retries=2)
        mock_sleep.assert_called_once_with(1.0)
