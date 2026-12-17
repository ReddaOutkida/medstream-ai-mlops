"""Extracteur clinique déterministe local (sans appel réseau externe).

Illustre concrètement les principes OCP et LSP (Chapitre 2 Slides 20-21) :
- Implémente `ClinicalExtractionProvider` de manière interchangeable avec `GeminiClinicalExtractor`.
- Permet les tests d'intégration locaux, le mode hors-ligne et les tests de charge JMeter
  sans dépendre des quotas d'une API tierce.
"""

import re

from medstream.core.interfaces import ClinicalExtractionProvider
from medstream.schemas.clinical import (
    Certainty,
    ClinicalEntity,
    ClinicalExtractionResponse,
    EntityType,
    MedicationAttributes,
    NegationStatus,
    Temporality,
)

_NEGATION_MARKERS = (
    "pas de ",
    "aucun ",
    "aucune ",
    "sans ",
    "nie ",
    "ni ",
    "exclu",
    "denies ",
    "no ",
    "without ",
    "ruled out ",
)

_CONDITION_TERMS = (
    "douleur thoracique",
    "céphalées",
    "fièvre",
    "migraine",
    "otite",
    "toux",
    "dyspnée",
    "hypertension",
    "diabète",
    "pneumonie",
    "angine",
    "chest pain",
    "fever",
    "headache",
    "cough",
)

_ANATOMY_TERMS = (
    "thorax",
    "poumon",
    "cœur",
    "abdomen",
    "genou gauche",
    "genou droit",
    "gorge",
    "cerveau",
    "left knee",
    "chest",
)

_PROCEDURE_TERMS = (
    "scanner",
    "irm",
    "radiographie",
    "bilan sanguin",
    "prise de sang",
    "ecg",
    "électrocardiogramme",
    "échographie",
    "mri",
    "x-ray",
)

_MEDICATION_PATTERN = re.compile(
    r"\b(?P<name>amoxicilline|paracétamol|ibuprofène|aspirine|doliprane|metformine|lisinopril)\b"
    r"(?:\s+(?P<dosage>\d+\s?(?:mg|g|ml|ui)))?",
    re.IGNORECASE,
)


def _is_negated(clause: str) -> bool:
    """Détermine si une proposition contient un marqueur explicite de négation."""
    lowered = clause.lower()
    return any(marker in lowered for marker in _NEGATION_MARKERS)


class LocalClinicalExtractor(ClinicalExtractionProvider):
    """Extracteur clinique léger basé sur des règles lexicales déterministes."""

    def extract_entities(
        self,
        session_id: str,
        segment_id: str,
        transcript_text: str,
        max_retries: int = 1,
    ) -> ClinicalExtractionResponse:
        """Extrait les entités cliniques clés à partir d'un segment de dictée."""
        cleaned = transcript_text.strip()
        if not cleaned:
            return ClinicalExtractionResponse(
                session_id=session_id,
                segment_id=segment_id,
                source_text=transcript_text,
                entities=[],
                summary="Segment de transcription vide.",
                phi_detected=False,
            )

        entities: list[ClinicalEntity] = []
        clauses = [c.strip() for c in re.split(r"[.;,!]+", cleaned) if c.strip()]

        for clause in clauses:
            lowered = clause.lower()
            negated = _is_negated(lowered)

            for term in _CONDITION_TERMS:
                if term in lowered:
                    entities.append(
                        ClinicalEntity(
                            entity_type=EntityType.CONDITION,
                            text=term,
                            normalized_value=term.capitalize(),
                            negation_status=(
                                NegationStatus.NEGATED if negated else NegationStatus.AFFIRMED
                            ),
                            temporality=Temporality.CURRENT,
                            certainty=Certainty.RULED_OUT if negated else Certainty.CONFIRMED,
                            evidence_text=clause,
                        )
                    )

            for term in _ANATOMY_TERMS:
                if term in lowered:
                    entities.append(
                        ClinicalEntity(
                            entity_type=EntityType.ANATOMY,
                            text=term,
                            normalized_value=term.capitalize(),
                            negation_status=NegationStatus.AFFIRMED,
                            temporality=Temporality.CURRENT,
                            certainty=Certainty.CONFIRMED,
                            evidence_text=clause,
                        )
                    )

            for term in _PROCEDURE_TERMS:
                if term in lowered:
                    entities.append(
                        ClinicalEntity(
                            entity_type=EntityType.TEST_PROCEDURE,
                            text=term,
                            normalized_value=term.upper() if len(term) <= 3 else term.capitalize(),
                            negation_status=(
                                NegationStatus.NEGATED if negated else NegationStatus.AFFIRMED
                            ),
                            temporality=Temporality.FUTURE,
                            certainty=Certainty.CONFIRMED,
                            evidence_text=clause,
                        )
                    )

            for match in _MEDICATION_PATTERN.finditer(clause):
                med_name = match.group("name")
                dosage = match.group("dosage")
                entities.append(
                    ClinicalEntity(
                        entity_type=EntityType.MEDICATION,
                        text=match.group(0),
                        normalized_value=med_name.capitalize(),
                        attributes=MedicationAttributes(dosage=dosage) if dosage else None,
                        negation_status=(
                            NegationStatus.NEGATED if negated else NegationStatus.AFFIRMED
                        ),
                        temporality=Temporality.CURRENT,
                        certainty=Certainty.CONFIRMED,
                        evidence_text=clause,
                    )
                )

        phi_detected = any(
            tag in cleaned
            for tag in ("[EMAIL_CAVIARDÉ]", "[TÉL_CAVIARDÉ]", "[IDENTIFIANT_CAVIARDÉ]")
        )

        summary = (
            f"Segment analysé localement : {len(entities)} entité(s) clinique(s) identifiée(s)."
        )
        return ClinicalExtractionResponse(
            session_id=session_id,
            segment_id=segment_id,
            source_text=cleaned,
            entities=entities,
            summary=summary,
            phi_detected=phi_detected,
        )
