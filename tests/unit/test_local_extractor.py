"""Tests unitaires pour l'extracteur clinique local déterministe."""

from medstream.schemas.clinical import Certainty, EntityType, NegationStatus
from medstream.services.local_extractor import LocalClinicalExtractor


def test_local_extractor_empty_text():
    """Vérifie le comportement sur un segment vide (cas limite)."""
    # Arrange
    extractor = LocalClinicalExtractor()

    # Act
    result = extractor.extract_entities("s1", "seg-0", "   ")

    # Assert
    assert result.entities == []
    assert result.phi_detected is False
    assert "vide" in result.summary.lower()


def test_local_extractor_extracts_all_entity_categories():
    """Vérifie l'extraction conjointe de conditions, anatomie, médicaments et examens."""
    # Arrange
    extractor = LocalClinicalExtractor()
    text = (
        "Patient avec toux et douleur au thorax. "
        "Pas de fièvre. "
        "Prescrire paracétamol 1000mg et prévoir un scanner."
    )

    # Act
    result = extractor.extract_entities("s1", "seg-1", text)

    # Assert
    types = {e.entity_type for e in result.entities}
    assert EntityType.CONDITION in types
    assert EntityType.ANATOMY in types
    assert EntityType.MEDICATION in types
    assert EntityType.TEST_PROCEDURE in types

    fever = next(e for e in result.entities if e.text == "fièvre")
    assert fever.negation_status == NegationStatus.NEGATED
    assert fever.certainty == Certainty.RULED_OUT

    med = next(e for e in result.entities if e.entity_type == EntityType.MEDICATION)
    assert med.attributes is not None
    assert med.attributes.dosage == "1000mg"


def test_local_extractor_detects_redacted_phi_marker():
    """Vérifie la détection d'un marqueur PHI préalablement caviardé."""
    # Arrange
    extractor = LocalClinicalExtractor()

    # Act
    result = extractor.extract_entities("s2", "seg-2", "Patient [EMAIL_CAVIARDÉ] stable.")

    # Assert
    assert result.phi_detected is True
