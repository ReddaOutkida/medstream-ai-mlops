"""Interfaces abstraites du système MedStream AI.

Ce module matérialise les principes SOLID abordés dans le Chapitre 2 :
- ISP (Interface Segregation Principle) : Interfaces spécialisées et ciblées
  plutôt qu'une seule interface monolithique.
- OCP (Open/Closed Principle) : Ouvert à de nouveaux modèles/fournisseurs
  (ex. Whisper, Ollama) sans altérer le code client.
- DIP (Dependency Inversion Principle) : Les composants haut niveau dépendent
  de ces abstractions et non d'implémentations concrètes.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from medstream.schemas.clinical import ClinicalExtractionResponse


class TranscriptionProvider(ABC):
    """Interface de service de transcription (Speech-to-Text).

    Respecte le principe ISP : Ne contient que les méthodes nécessaires
    au traitement du flux audio en streaming.
    """

    @abstractmethod
    def start_stream(
        self,
        session_id: str,
        on_partial_transcript: Callable[[str], None],
        on_final_transcript: Callable[[str, str], None],
    ) -> None:
        """Démarre une session de transcription streaming."""
        pass

    @abstractmethod
    def send_audio_chunk(self, chunk: bytes) -> None:
        """Envoie un fragment audio linéaire brut (PCM 16kHz)."""
        pass

    @abstractmethod
    def close_stream(self) -> None:
        """Ferme proprement la connexion de streaming."""
        pass


class ClinicalExtractionProvider(ABC):
    """Interface du moteur d'inférence LLM pour l'extraction clinique.

    Permet d'interchanger les moteurs d'inférence (Gemini, Mistral, Llama, Ollama)
    en respectant le principe de substitution de Liskov (LSP).
    """

    @abstractmethod
    def extract_entities(
        self,
        session_id: str,
        segment_id: str,
        transcript_text: str,
        max_retries: int = 3,
    ) -> ClinicalExtractionResponse:
        """Extrait les entités cliniques structurées à partir d'un segment de transcription."""
        pass


class SanitizerProvider(ABC):
    """Interface de gouvernance et détection des données de santé sensibles (PHI)."""

    @abstractmethod
    def sanitize(self, text: str) -> tuple[str, bool]:
        """Caviarde les données nominatives et retourne le texte nettoyé avec un indicateur."""
        pass


class StorageProvider(ABC):
    """Interface de persistance et stockage externe."""

    @abstractmethod
    def save_record(self, data: dict[str, Any]) -> bool:
        """Enregistre un enregistrement de manière idempotente."""
        pass
