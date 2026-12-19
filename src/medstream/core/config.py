"""Gestion de la configuration applicative selon les principes 12-Factor App.

Découplage strict entre le code et les paramètres d'exécution (Chapitre 2 Slide 12).
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

from medstream.core.exceptions import ConfigurationError


class Settings(BaseSettings):
    """Paramètres applicatifs validés et typés."""

    # Environnement
    environment: str = "development"
    debug: bool = True
    port: int = 5000
    host: str = "127.0.0.1"
    secret_key: str = "default-insecure-dev-key"

    # Fournisseur Speech-to-Text
    assemblyai_api_key: str = ""
    assemblyai_sample_rate: int = 16000
    assemblyai_speech_model: str = "universal-3-6-pro"

    # Fournisseur LLM Inférence
    extractor_mode: str = "auto"  # "auto", "local", or "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_temperature: float = 0.1

    # Stockage & Persistance
    google_application_credentials: str = "service-account.json"
    google_service_account_json: str = ""
    google_sheets_spreadsheet_id: str = ""
    google_sheets_worksheet_name: str = "Transcriptions"

    # Gouvernance et Sécurité
    enable_phi_redaction: bool = True
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def load_yaml_config(path: str = "config/settings.yaml") -> dict[str, Any]:
    """Charge le fichier YAML de configuration s'il existe."""
    config_file = Path(path)
    if not config_file.exists():
        return {}
    try:
        with open(config_file, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        raise ConfigurationError(f"Erreur de lecture du fichier YAML {path}: {e}") from e


def get_settings() -> Settings:
    """Instancie et retourne les paramètres de configuration."""
    return Settings()
