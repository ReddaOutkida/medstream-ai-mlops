"""Configuration des fixtures globales pour la suite de tests Pytest."""

import os

import pytest

# Garantit que la suite unitaire reste déterministe même si un fichier .env local existe.
os.environ.setdefault("EXTRACTOR_MODE", "local")

from medstream.schemas.clinical import (
    Certainty,
    ClinicalEntity,
    ClinicalExtractionResponse,
    EntityType,
    MedicationAttributes,
    NegationStatus,
    ReviewStatus,
    Temporality,
)


@pytest.fixture
def sample_clinical_entity() -> ClinicalEntity:
    """Fixture fournissant une entité clinique type."""
    return ClinicalEntity(
        entity_type=EntityType.MEDICATION,
        text="amoxicilline 500mg",
        normalized_value="Amoxicilline",
        attributes=MedicationAttributes(
            dosage="500mg",
            route="oral",
            frequency="3 fois par jour",
        ),
        negation_status=NegationStatus.AFFIRMED,
        temporality=Temporality.CURRENT,
        certainty=Certainty.CONFIRMED,
        evidence_text="Prescription d'amoxicilline 500mg par voie orale 3 fois par jour.",
        review_status=ReviewStatus.PENDING_REVIEW,
    )


@pytest.fixture
def sample_extraction_response(
    sample_clinical_entity: ClinicalEntity,
) -> ClinicalExtractionResponse:
    """Fixture fournissant une réponse d'extraction structurée."""
    return ClinicalExtractionResponse(
        session_id="session-test-001",
        segment_id="session-test-001-seg-1",
        source_text="Patient présentant une otite, début d'amoxicilline 500mg.",
        entities=[sample_clinical_entity],
        summary="Traitement antibiotique instauré pour otite aiguë.",
        phi_detected=False,
    )
