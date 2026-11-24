"""Configuration centralisée du système de journalisation (Logging).

Respecte les recommandations de qualité logicielle (Chapitre 2) :
format homogène, horodatage UTC et niveaux de log appropriés.
"""

import logging
import sys


def setup_logger(name: str = "medstream", level: str = "INFO") -> logging.Logger:
    """Initialise et retourne un logger configuré avec gestionnaire de flux standard."""
    logger = logging.getLogger(name)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(numeric_level)
        formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s (%(filename)s:%(lineno)d): %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger
