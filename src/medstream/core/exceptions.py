"""Exceptions du domaine MedStream AI.

Hiérarchie claire d'exceptions pour un traitement des erreurs robuste
conformément aux standards de qualité logicielle (Chapitre 2).
"""


class MedStreamError(Exception):
    """Exception de base pour toutes les erreurs du système MedStream AI."""

    pass


class ConfigurationError(MedStreamError):
    """Levée lorsqu'une variable d'environnement ou une clé de configuration est manquante ou invalide."""

    pass


class STTServiceError(MedStreamError):
    """Erreur survenant lors de la transcription audio en temps réel."""

    pass


class LLMExtractionError(MedStreamError):
    """Erreur survenant lors de l'inférence ou du parsing structuré du LLM."""

    pass


class StorageError(MedStreamError):
    """Erreur survenant lors de l'export ou de la persistance des données."""

    pass


class MedicalSafetyError(MedStreamError):
    """Erreur de gouvernance levée lors d'une violation de sécurité clinique ou de confidentialité."""

    pass
