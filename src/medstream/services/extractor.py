"""Moteur d'inférence LLM pour l'extraction structurée d'entités cliniques.

Respecte :
- SRP : Responsable uniquement de la conversion du texte en entités médicales.
- LSP : Peut être substitué par toute autre implémentation de ClinicalExtractionProvider.
- DIP : Dépend de l'interface ClinicalExtractionProvider.
"""

import time
from typing import Any

from medstream.core.exceptions import LLMExtractionError
from medstream.core.interfaces import ClinicalExtractionProvider
from medstream.schemas.clinical import (
    ClinicalExtractionResponse,
    GeminiExtractionPayload,
)
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.extractor")

SYSTEM_INSTRUCTION = """Tu es un médecin assistant expert en extraction d'informations médicales structurées.
Ton rôle est d'analyser le segment de dictée clinique transcrit et d'extraire les entités médicales
avec une rigueur absolue.

Règles impératives :
1. Extraction fondée (Grounding) : N'invente AUCUNE information. Extrais uniquement ce qui est prononcé.
2. Catégories :
   - PHI : Identifiants, noms de patients/médecins, dates, coordonnées.
   - CONDITION : Diagnostics, symptômes, pathologies, plaintes.
   - ANATOMY : Régions anatomiques, organes, latéralités (gauche, droite).
   - MEDICATION : Médicaments, molécules, vitamines (extraire posologie, voie et fréquence si mentionnées).
   - TEST_PROCEDURE : Examens paracliniques, imagerie (scanner, IRM), biologie, interventions chirurgicales.
3. Négation et Certitude (CRITIQUE pour la sécurité clinique) :
   - Si un symptôme est nié ou exclu (ex. "pas de douleur", "pas de fièvre"), negation_status="NEGATED" et certainty="RULED_OUT".
   - Si affirmé : negation_status="AFFIRMED" et certainty="CONFIRMED".
   - Si douteux/différentiel : certainty="SUSPECTED".
4. Synthèse : Fournis un résumé clinique objectif en une phrase.
"""


class GeminiClinicalExtractor(ClinicalExtractionProvider):
    """Implémentation du moteur d'extraction clinique s'appuyant sur l'API Google Gemini."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str = "gemini-2.5-flash",
        client: Any | None = None,
    ):
        self.api_key = api_key
        self.model_name = model_name
        self._client = client

    def _get_client(self) -> Any:
        """Initialisation paresseuse (lazy-loading) du client Gemini."""
        if self._client is None:
            if not self.api_key:
                raise LLMExtractionError("Clé d'API Gemini manquante pour l'inférence.")
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def extract_entities(
        self,
        session_id: str,
        segment_id: str,
        transcript_text: str,
        max_retries: int = 3,
    ) -> ClinicalExtractionResponse:
        """Extrait les entités avec stratégie de réessais exponentiels (Exponential Backoff)."""
        cleaned_text = transcript_text.strip()
        if not cleaned_text:
            return ClinicalExtractionResponse(
                session_id=session_id,
                segment_id=segment_id,
                source_text=transcript_text,
                entities=[],
                summary="Segment de transcription vide.",
                phi_detected=False,
            )

        attempt = 0
        backoff = 1.0

        while attempt < max_retries:
            attempt += 1
            try:
                logger.info(
                    "Envoi du segment %s vers %s (Tentative %d/%d)",
                    segment_id,
                    self.model_name,
                    attempt,
                    max_retries,
                )

                client = self._get_client()
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=f'Analyse ce segment médical :\n\n"{cleaned_text}"',
                    config={
                        "system_instruction": SYSTEM_INSTRUCTION,
                        "response_mime_type": "application/json",
                        "response_schema": GeminiExtractionPayload,
                        "temperature": 0.1,
                    },
                )

                parsed: GeminiExtractionPayload | None = getattr(response, "parsed", None)
                if not parsed or not isinstance(parsed, GeminiExtractionPayload):
                    parsed = GeminiExtractionPayload(
                        entities=[],
                        summary="Réponse reçue sans schéma valide.",
                        phi_detected=False,
                    )

                return ClinicalExtractionResponse(
                    session_id=session_id,
                    segment_id=segment_id,
                    source_text=cleaned_text,
                    entities=parsed.entities,
                    summary=parsed.summary,
                    phi_detected=parsed.phi_detected,
                )

            except Exception as exc:
                logger.warning(
                    "Échec tentative %d/%d pour segment %s : %s",
                    attempt,
                    max_retries,
                    segment_id,
                    exc,
                )
                if attempt >= max_retries:
                    logger.error("Nombre maximal de tentatives atteint pour %s", segment_id)
                    raise LLMExtractionError(
                        f"Inférence LLM échouée après {max_retries} tentatives : {exc}"
                    ) from exc
                time.sleep(backoff)
                backoff *= 2.0

        return ClinicalExtractionResponse(
            session_id=session_id,
            segment_id=segment_id,
            source_text=cleaned_text,
            entities=[],
            summary="Échec d'extraction après réessais.",
            phi_detected=False,
        )
