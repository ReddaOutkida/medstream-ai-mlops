"""Tests unitaires du pipeline clinique avec injection de dépendances et Mocks.

Démontre le respect des principes SOLID :
- Le pipeline dépend d'une abstraction (DIP).
- On peut tester le comportement unitairement sans dépendre du réseau ni d'un LLM externe.
"""

from unittest.mock import MagicMock

from medstream.core.interfaces import ClinicalExtractionProvider, SanitizerProvider
from medstream.schemas.clinical import (
    Certainty,
    ClinicalEntity,
    ClinicalExtractionResponse,
    EntityType,
    NegationStatus,
)
from medstream.services.pipeline import ClinicalPipeline


def test_pipeline_process_segment_success(sample_clinical_entity: ClinicalEntity):
    """Vérifie l'exécution nominale du pipeline clinique avec composants simulés (Mocks)."""
    # Arrange (Préparation des dépendances mockées)
    mock_extractor = MagicMock(spec=ClinicalExtractionProvider)
    mock_sanitizer = MagicMock(spec=SanitizerProvider)

    # Configuration des retours simulés
    mock_sanitizer.sanitize.return_value = ("Texte médical sans PHI", False)
    mock_extractor.extract_entities.return_value = ClinicalExtractionResponse(
        session_id="session-001",
        segment_id="session-001-seg-1",
        source_text="Texte médical sans PHI",
        entities=[sample_clinical_entity],
        summary="Observation clinique traitée.",
        phi_detected=False,
    )

    pipeline = ClinicalPipeline(extractor=mock_extractor, sanitizer=mock_sanitizer)

    # Act (Exécution du pipeline)
    result = pipeline.process_segment(
        session_id="session-001",
        segment_id="session-001-seg-1",
        raw_transcript="Texte médical sans PHI",
    )

    # Assert (Vérifications)
    mock_sanitizer.sanitize.assert_called_once_with("Texte médical sans PHI")
    mock_extractor.extract_entities.assert_called_once_with(
        session_id="session-001",
        segment_id="session-001-seg-1",
        transcript_text="Texte médical sans PHI",
    )
    assert result.session_id == "session-001"
    assert len(result.entities) == 1
    assert result.entities[0].entity_type == EntityType.MEDICATION
    assert result.phi_detected is False


def test_pipeline_detects_and_propagates_phi():
    """Vérifie que la présence de PHI détectée par le sanitizer est bien propagée."""
    # Arrange
    mock_extractor = MagicMock(spec=ClinicalExtractionProvider)
    mock_sanitizer = MagicMock(spec=SanitizerProvider)

    mock_sanitizer.sanitize.return_value = ("Patient [TÉL_CAVIARDÉ] souffre de migraine", True)
    mock_extractor.extract_entities.return_value = ClinicalExtractionResponse(
        session_id="session-002",
        segment_id="session-002-seg-1",
        source_text="Patient [TÉL_CAVIARDÉ] souffre de migraine",
        entities=[
            ClinicalEntity(
                entity_type=EntityType.CONDITION,
                text="migraine",
                negation_status=NegationStatus.AFFIRMED,
                certainty=Certainty.CONFIRMED,
                evidence_text="souffre de migraine",
            )
        ],
        summary="Migraine confirmée.",
        phi_detected=False,
    )

    pipeline = ClinicalPipeline(extractor=mock_extractor, sanitizer=mock_sanitizer)

    # Act
    result = pipeline.process_segment(
        session_id="session-002",
        segment_id="session-002-seg-1",
        raw_transcript="Patient 0601020304 souffre de migraine",
    )

    # Assert
    assert result.phi_detected is True
    assert len(result.entities) == 1
