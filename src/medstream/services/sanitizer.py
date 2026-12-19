"""Service de caviardage et détection des données de santé protégées (PHI).

Applique le principe de responsabilité unique (SRP) : ce composant a pour
seule mission la détection et la désidentification des données sensibles.
"""

import re

from medstream.core.interfaces import SanitizerProvider
from medstream.utils.logger import setup_logger

logger = setup_logger("medstream.sanitizer")


class PHISanitizerService(SanitizerProvider):
    """Implémentation concrète du service de caviardage de données PHI."""

    # Motifs d'expressions régulières linéaires (sans backtracking super-linéaire)
    PHONE_REGEX = re.compile(r"(?:\b0\d{9}\b|\+?\d{1,3}[-.\s]\d{1,4}(?:[-.\s]\d{2,4}){1,4})")
    EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")
    SSN_IPP_REGEX = re.compile(
        r"\b(IPP|SSN|DOSSIER|NSS)\s*[:#]?\s*([0-9A-Z]{6,15})\b", re.IGNORECASE
    )

    def sanitize(self, text: str) -> tuple[str, bool]:
        """Caviarde les téléphones, e-mails et identifiants patients trouvés dans le texte.

        Returns:
            tuple[str, bool]: (texte caviardé, présence de PHI détectée)
        """
        if not text:
            return "", False

        phi_found = False
        sanitized = text

        if self.EMAIL_REGEX.search(sanitized):
            sanitized = self.EMAIL_REGEX.sub("[EMAIL_CAVIARDÉ]", sanitized)
            phi_found = True

        if self.PHONE_REGEX.search(sanitized):
            sanitized = self.PHONE_REGEX.sub("[TÉL_CAVIARDÉ]", sanitized)
            phi_found = True

        if self.SSN_IPP_REGEX.search(sanitized):
            sanitized = self.SSN_IPP_REGEX.sub(r"\1: [IDENTIFIANT_CAVIARDÉ]", sanitized)
            phi_found = True

        if phi_found:
            logger.info("Données PHI sensibles détectées et caviardées dans le segment.")

        return sanitized, phi_found
