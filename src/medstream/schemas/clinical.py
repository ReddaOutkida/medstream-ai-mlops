"""Schémas de validation Pydantic pour les entités et données cliniques.

Garantit la validation stricte des données en entrée et en sortie de modèle,
essentielle pour la fiabilité d'un système intelligent en santé.
"""

from enum import StrEnum

from pydantic import BaseModel, Field


class EntityType(StrEnum):
    """Catégories d'entités médicales reconnues."""

    PHI = "PHI"
    CONDITION = "CONDITION"
    ANATOMY = "ANATOMY"
    MEDICATION = "MEDICATION"
    TEST_PROCEDURE = "TEST_PROCEDURE"


class NegationStatus(StrEnum):
    """Statut de négation clinique (fondamental pour la sûreté médicale)."""

    AFFIRMED = "AFFIRMED"
    NEGATED = "NEGATED"
    UNCERTAIN = "UNCERTAIN"


class Temporality(StrEnum):
    """Temporalité de l'observation clinique."""

    CURRENT = "CURRENT"
    HISTORICAL = "HISTORICAL"
    FUTURE = "FUTURE"


class Certainty(StrEnum):
    """Degré de certitude diagnostique."""

    CONFIRMED = "CONFIRMED"
    SUSPECTED = "SUSPECTED"
    RULED_OUT = "RULED_OUT"


class ReviewStatus(StrEnum):
    """Statut de validation par le praticien (Human-in-the-loop)."""

    PENDING_REVIEW = "PENDING_REVIEW"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class MedicationAttributes(BaseModel):
    """Attributs détaillés d'une prescription médicamenteuse."""

    dosage: str | None = Field(default=None, description="Posologie (ex. 500mg, 10 UI)")
    route: str | None = Field(default=None, description="Voie d'administration (ex. oral, IV)")
    frequency: str | None = Field(
        default=None, description="Fréquence d'administration (ex. 1x par jour, si besoin)"
    )


class ClinicalEntity(BaseModel):
    """Modèle unifié d'une entité clinique extraite."""

    entity_type: EntityType = Field(description="Type d'entité normalisé")
    text: str = Field(description="Segment textuel verbatim extrait de la transcription")
    normalized_value: str | None = Field(
        default=None, description="Terme médical standardisé ou forme canonique"
    )
    attributes: MedicationAttributes | None = Field(
        default=None, description="Attributs de médication si applicable"
    )
    negation_status: NegationStatus = Field(
        default=NegationStatus.AFFIRMED,
        description="Indique si le symptôme ou la pathologie est affirmé ou nié",
    )
    temporality: Temporality = Field(
        default=Temporality.CURRENT,
        description="Temporalité : observation actuelle, antécédent ou projet",
    )
    certainty: Certainty = Field(
        default=Certainty.CONFIRMED,
        description="Niveau de certitude : confirmé, suspecté ou exclu",
    )
    evidence_text: str = Field(description="Segment contextuel ou phrase servant de preuve")
    review_status: ReviewStatus = Field(default=ReviewStatus.PENDING_REVIEW)


class GeminiExtractionPayload(BaseModel):
    """Schéma contractuel imposé pour la sortie JSON structurée du LLM."""

    entities: list[ClinicalEntity] = Field(default_factory=list)
    summary: str = Field(description="Synthèse clinique objective en une phrase")
    phi_detected: bool = Field(
        default=False, description="Vrai si des données nominatives (PHI) ont été détectées"
    )


class ClinicalExtractionResponse(BaseModel):
    """Résultat enrichi associé à un segment d'enregistrement spécifique."""

    session_id: str
    segment_id: str
    source_text: str
    entities: list[ClinicalEntity] = Field(default_factory=list)
    summary: str = ""
    phi_detected: bool = False
    review_status: ReviewStatus = ReviewStatus.PENDING_REVIEW
    schema_version: str = "v1.0.0"
