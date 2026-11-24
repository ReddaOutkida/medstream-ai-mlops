"""Tests unitaires des schémas de données cliniques.

Pattern respecté : ARRANGE -> ACT -> ASSERT (Chapitre 3 Slide 17).
"""

import pytest
from pydantic import ValidationError

from medstream.schemas.clinical import (
    Certainty,
    ClinicalEntity,
    EntityType,
    MedicationAttributes,
    NegationStatus,
    Temporality,
)


def test_clinical_entity_validation_success():
    """Valide l'instanciation correcte d'une entité clinique avec statut de négation."""
    # Arrange
    entity_data = {
        "entity_type": EntityType.CONDITION,
        "text": "douleur thoracique",
        "negation_status": NegationStatus.NEGATED,
        "temporality": Temporality.CURRENT,
        "certainty": Certainty.RULED_OUT,
        "evidence_text": "Le patient nie toute douleur thoracique.",
    }

    # Act
    entity = ClinicalEntity(**entity_data)

    # Assert
    assert entity.entity_type == EntityType.CONDITION
    assert entity.negation_status == NegationStatus.NEGATED
    assert entity.certainty == Certainty.RULED_OUT
    assert entity.text == "douleur thoracique"


def test_clinical_entity_validation_failure_on_invalid_enum():
    """Vérifie que Pydantic rejette un type d'entité non répertorié."""
    # Arrange
    invalid_data = {
        "entity_type": "UNKNOWN_CATEGORY",
        "text": "fièvre",
        "evidence_text": "Présence de fièvre modérée.",
    }

    # Act & Assert
    with pytest.raises(ValidationError):
        ClinicalEntity(**invalid_data)


def test_medication_attributes_optional_fields():
    """Vérifie que les attributs médicamenteux peuvent être partiellement renseignés."""
    # Arrange & Act
    med_attr = MedicationAttributes(dosage="1000mg")

    # Assert
    assert med_attr.dosage == "1000mg"
    assert med_attr.route is None
    assert med_attr.frequency is None
