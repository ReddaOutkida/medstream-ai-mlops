"""Validation automatisée des résultats Apache JMeter (TP Intégrateur Section 10.3).

Critères d'acceptation par défaut (conformes au TP) :
- Taux d'erreur <= 1 % (0.01)
- Temps de réponse P95 <= 500 ms
"""

import csv
import math
import sys
from pathlib import Path
from typing import Any


def _resolve_jtl_path(jtl_path: str, allowed_root: Path | None = None) -> Path:
    """Résout et valide le chemin du fichier JTL pour prévenir toute traversée de répertoire."""
    resolved = Path(jtl_path).resolve()
    if allowed_root is not None:
        root_resolved = allowed_root.resolve()
        if not resolved.is_relative_to(root_resolved):
            raise ValueError(f"Chemin JTL non autorisé hors du répertoire de travail : {jtl_path}")
    return resolved


def analyze_jtl(
    jtl_path: str = "results.jtl",
    max_error_rate: float = 0.01,
    max_p95_ms: float = 500.0,
    allowed_root: Path | None = None,
) -> dict[str, Any]:
    """Analyse un fichier JTL généré par Apache JMeter et vérifie les seuils SLA."""
    path = _resolve_jtl_path(jtl_path, allowed_root=allowed_root)
    if not path.is_file():
        raise FileNotFoundError(f"JMeter results file not found: {jtl_path}")

    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise ValueError("No JMeter results")

    errors = sum(row["success"].lower() != "true" for row in rows)
    times = sorted(int(row["elapsed"]) for row in rows)
    timestamps = [int(row["timeStamp"]) for row in rows]

    total = len(rows)
    error_rate = errors / total
    avg_ms = sum(times) / total
    p95_index = max(0, math.ceil(0.95 * total) - 1)
    p95_ms = times[p95_index]

    duration_sec = max((max(timestamps) - min(timestamps)) / 1000.0, 0.001)
    throughput_rps = total / duration_sec

    summary = {
        "requests": total,
        "errors": errors,
        "error_rate": error_rate,
        "avg_ms": round(avg_ms, 2),
        "p95_ms": p95_ms,
        "min_ms": times[0],
        "max_ms": times[-1],
        "throughput_rps": round(throughput_rps, 2),
    }

    print(f"Requests: {summary['requests']}")
    print(f"Error rate: {summary['error_rate']:.4f}")
    print(f"Avg: {summary['avg_ms']} ms")
    print(f"P95: {summary['p95_ms']} ms")
    print(f"Throughput: {summary['throughput_rps']} req/s")

    if error_rate > max_error_rate or p95_ms > max_p95_ms:
        raise ValueError(
            f"Performance validation failed (error_rate={error_rate:.4f}, p95={p95_ms}ms)"
        )

    return summary


if __name__ == "__main__":  # pragma: no cover
    workspace_root = Path.cwd().resolve()
    raw_name = Path(sys.argv[1]).name if len(sys.argv) > 1 else "results.jtl"
    safe_target = (workspace_root / raw_name).resolve()
    if len(sys.argv) > 1 and Path(sys.argv[1]).parent != Path("."):
        safe_target = (workspace_root / sys.argv[1]).resolve()
    analyze_jtl(str(safe_target), allowed_root=workspace_root)
