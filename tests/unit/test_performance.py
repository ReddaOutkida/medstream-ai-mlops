"""Tests unitaires du script de validation de performance JMeter."""

import importlib.util
from pathlib import Path

import pytest

_CHECK_RESULTS_PATH = Path(__file__).resolve().parents[2] / "performance" / "check_results.py"
_SPEC = importlib.util.spec_from_file_location("check_results", _CHECK_RESULTS_PATH)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
analyze_jtl = _MODULE.analyze_jtl


def test_analyze_jtl_passes_under_thresholds(tmp_path: Path):
    """Vérifie le succès lorsque P95 <= 500 ms et erreurs <= 1 %."""
    # Arrange
    jtl = tmp_path / "ok.jtl"
    jtl.write_text(
        "timeStamp,elapsed,label,responseCode,success\n"
        "1000,40,POST /predict,200,true\n"
        "1050,60,POST /predict,200,true\n"
        "1100,120,POST /predict,200,true\n",
        encoding="utf-8",
    )

    # Act
    summary = analyze_jtl(str(jtl))

    # Assert
    assert summary["requests"] == 3
    assert summary["error_rate"] == 0.0
    assert summary["p95_ms"] <= 500


def test_analyze_jtl_fails_when_p95_exceeds_limit(tmp_path: Path):
    """Vérifie le blocage si le P95 dépasse 500 ms."""
    # Arrange
    jtl = tmp_path / "slow.jtl"
    jtl.write_text(
        "timeStamp,elapsed,label,responseCode,success\n"
        "1000,800,POST /predict,200,true\n"
        "1100,900,POST /predict,200,true\n",
        encoding="utf-8",
    )

    # Act & Assert
    with pytest.raises(ValueError, match="Performance validation failed"):
        analyze_jtl(str(jtl))


def test_analyze_jtl_fails_on_high_error_rate(tmp_path: Path):
    """Vérifie le blocage si le taux d'erreur dépasse 1 %."""
    # Arrange
    jtl = tmp_path / "errors.jtl"
    jtl.write_text(
        "timeStamp,elapsed,label,responseCode,success\n"
        "1000,30,POST /predict,200,true\n"
        "1050,35,POST /predict,500,false\n",
        encoding="utf-8",
    )

    # Act & Assert
    with pytest.raises(ValueError, match="Performance validation failed"):
        analyze_jtl(str(jtl))


def test_analyze_jtl_raises_on_empty_or_missing(tmp_path: Path):
    """Vérifie la gestion des fichiers manquants ou vides."""
    # Arrange
    empty_jtl = tmp_path / "empty.jtl"
    empty_jtl.write_text("timeStamp,elapsed,label,responseCode,success\n", encoding="utf-8")

    # Act & Assert
    with pytest.raises(FileNotFoundError):
        analyze_jtl(str(tmp_path / "missing.jtl"))

    with pytest.raises(ValueError, match="No JMeter results"):
        analyze_jtl(str(empty_jtl))


def test_analyze_jtl_blocks_path_traversal(tmp_path: Path):
    """Vérifie le blocage de traversée de répertoire hors de allowed_root."""
    # Arrange
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "secret.jtl"
    outside.write_text("timeStamp,elapsed,label,responseCode,success\n", encoding="utf-8")

    # Act & Assert
    with pytest.raises(ValueError, match="Chemin JTL non autorisé"):
        analyze_jtl(str(outside), allowed_root=root)
