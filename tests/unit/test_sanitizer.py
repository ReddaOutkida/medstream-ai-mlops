"""Tests unitaires du service de protection et caviardage PHI.

Pattern respecté : ARRANGE -> ACT -> ASSERT (Chapitre 3 Slide 17).
"""

from medstream.services.sanitizer import PHISanitizerService


def test_sanitize_no_phi():
    """Vérifie qu'un texte sans informations sensibles n'est pas modifié."""
    # Arrange
    sanitizer = PHISanitizerService()
    input_text = "Patient de 45 ans se plaignant d'une toux grasse depuis 3 jours."

    # Act
    output_text, phi_detected = sanitizer.sanitize(input_text)

    # Assert
    assert output_text == input_text
    assert phi_detected is False


def test_sanitize_email_and_phone():
    """Vérifie la détection et le masquage des e-mails et coordonnées téléphoniques."""
    # Arrange
    sanitizer = PHISanitizerService()
    input_text = "Joindre le médecin traitant à dr.martin@hopital.fr ou au 06 12 34 56 78."

    # Act
    output_text, phi_detected = sanitizer.sanitize(input_text)

    # Assert
    assert phi_detected is True
    assert "dr.martin@hopital.fr" not in output_text
    assert "[EMAIL_CAVIARDÉ]" in output_text
    assert "[TÉL_CAVIARDÉ]" in output_text


def test_sanitize_patient_ssn_or_ipp():
    """Vérifie le caviardage de l'identifiant patient permanent (IPP)."""
    # Arrange
    sanitizer = PHISanitizerService()
    input_text = "Dossier patient IPP: 987654321 admis en service de cardiologie."

    # Act
    output_text, phi_detected = sanitizer.sanitize(input_text)

    # Assert
    assert phi_detected is True
    assert "987654321" not in output_text
    assert "[IDENTIFIANT_CAVIARDÉ]" in output_text
