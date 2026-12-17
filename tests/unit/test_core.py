"""Tests unitaires de la configuration, du logger et du stockage pipeline."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from medstream.core.config import Settings, get_settings, load_yaml_config
from medstream.core.exceptions import ConfigurationError
from medstream.core.interfaces import (
    ClinicalExtractionProvider,
    SanitizerProvider,
    StorageProvider,
)
from medstream.schemas.clinical import ClinicalExtractionResponse
from medstream.services.pipeline import ClinicalPipeline
from medstream.utils.logger import setup_logger


def test_load_yaml_config_existing():
    """Vérifie le chargement du fichier config/settings.yaml."""
    # Act
    data = load_yaml_config("config/settings.yaml")

    # Assert
    assert isinstance(data, dict)
    assert data["app"]["name"] == "MedStream AI"


def test_load_yaml_config_missing_returns_empty_dict():
    """Vérifie qu'un chemin YAML inexistant retourne un dictionnaire vide."""
    # Act & Assert
    assert load_yaml_config("config/does_not_exist.yaml") == {}


def test_load_yaml_config_invalid_yaml_raises(tmp_path: Path):
    """Vérifie qu'un YAML corrompu lève une ConfigurationError."""
    # Arrange
    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text("app:\n  name: [unclosed", encoding="utf-8")

    # Act & Assert
    with pytest.raises(ConfigurationError):
        load_yaml_config(str(bad_file))


def test_get_settings_defaults():
    """Vérifie l'instanciation des paramètres applicatifs par défaut."""
    # Act
    settings = get_settings()

    # Assert
    assert isinstance(settings, Settings)
    assert settings.extractor_mode in {"auto", "local", "gemini"}
    assert settings.enable_phi_redaction is True


def test_setup_logger_returns_configured_logger():
    """Vérifie l'initialisation d'un logger nommé avec gestionnaire."""
    # Act
    logger = setup_logger("medstream.test_logger", level="DEBUG")

    # Assert
    assert logger.name == "medstream.test_logger"
    assert len(logger.handlers) >= 1


def test_pipeline_invokes_storage_when_configured():
    """Vérifie que le pipeline persiste l'enregistrement si StorageProvider est injecté."""
    # Arrange
    mock_extractor = MagicMock(spec=ClinicalExtractionProvider)
    mock_sanitizer = MagicMock(spec=SanitizerProvider)
    mock_storage = MagicMock(spec=StorageProvider)

    mock_sanitizer.sanitize.return_value = ("Texte propre", False)
    mock_extractor.extract_entities.return_value = ClinicalExtractionResponse(
        session_id="s-store",
        segment_id="seg-1",
        source_text="Texte propre",
        entities=[],
        summary="Rien à signaler.",
        phi_detected=False,
    )
    mock_storage.save_record.return_value = True

    pipeline = ClinicalPipeline(
        extractor=mock_extractor,
        sanitizer=mock_sanitizer,
        storage=mock_storage,
    )

    # Act
    pipeline.process_segment("s-store", "seg-1", "Texte propre")

    # Assert
    mock_storage.save_record.assert_called_once()
