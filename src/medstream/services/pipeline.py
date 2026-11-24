"""Orchestrateur de traitement clinique (Pipeline).

Illustration directe du principe d'inversion des dépendances (DIP - Chapitre 2 Slide 23) :
Ce composant haut niveau orchestre le flux sans dépendre directement des SDK
(Google Gemini, AssemblyAI, Google Sheets), mais uniquement d'abstractions (interfaces).
"""

from typing import Any

from medstream.core.interfaces import (
    ClinicalExtractionProvider,
    SanitizerProvider,
    StorageProvider,
)
from medstream.schemas.clinical import ClinicalExtractionResponse
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.pipeline")


class ClinicalPipeline:
    """Orchestrateur découplé pour l'analyse et la persistance des données médicales.

    Injection des dépendances via le constructeur :
    - extractor : ClinicalExtractionProvider (abstraction)
    - sanitizer : SanitizerProvider (abstraction)
    - storage : StorageProvider optionnel (abstraction)
    """

    def __init__(
        self,
        extractor: ClinicalExtractionProvider,
        sanitizer: SanitizerProvider,
        storage: StorageProvider | None = None,
    ):
        self.extractor = extractor
        self.sanitizer = sanitizer
        self.storage = storage

    def process_segment(
        self,
        session_id: str,
        segment_id: str,
        raw_transcript: str,
    ) -> ClinicalExtractionResponse:
        """Exécute la chaîne de traitement complète sur un segment validé."""
        logger.info(
            "Début du traitement pipeline pour [session=%s, seg=%s]", session_id, segment_id
        )

        # 1. Caviardage préalable des données nominatives (Gouvernance & Protection des données)
        sanitized_text, phi_in_text = self.sanitizer.sanitize(raw_transcript)

        # 2. Inférence LLM pour l'extraction structurée
        response = self.extractor.extract_entities(
            session_id=session_id,
            segment_id=segment_id,
            transcript_text=sanitized_text,
        )

        # 3. Consolidation de l'indicateur PHI
        if phi_in_text:
            response.phi_detected = True

        # 4. Sauvegarde persistante découplée si configurée
        if self.storage:
            payload: dict[str, Any] = {
                "session_id": response.session_id,
                "segment_id": response.segment_id,
                "source_text": response.source_text,
                "entities_count": len(response.entities),
                "phi_detected": response.phi_detected,
                "summary": response.summary,
            }
            self.storage.save_record(payload)

        logger.info(
            "Fin du traitement pour %s : %d entités extraites (PHI=%s)",
            segment_id,
            len(response.entities),
            response.phi_detected,
        )
        return response
