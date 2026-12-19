"""Tests unitaires vérifiant la validité de la configuration Prometheus & Grafana (Phase 6)."""

import json
from pathlib import Path

import yaml

MONITORING_DIR = Path(__file__).resolve().parents[2] / "monitoring"


def test_prometheus_config_targets_render_metrics() -> None:
    """Vérifie que prometheus.yml cible l'endpoint /metrics HTTPS sur Render."""
    prom_file = MONITORING_DIR / "prometheus.yml"
    assert prom_file.is_file()
    data = yaml.safe_load(prom_file.read_text(encoding="utf-8"))
    assert data["global"]["scrape_interval"] == "15s"
    scrape_cfg = data["scrape_configs"][0]
    assert scrape_cfg["job_name"] == "medstream-api-render"
    assert scrape_cfg["scheme"] == "https"
    assert scrape_cfg["metrics_path"] == "/metrics"
    assert "medstream-ai-mlops.onrender.com" in scrape_cfg["static_configs"][0]["targets"]


def test_monitoring_compose_exposes_prometheus_and_grafana() -> None:
    """Vérifie que monitoring/docker-compose.yml orchestre Prometheus (9090) et Grafana (3000)."""
    compose_file = MONITORING_DIR / "docker-compose.yml"
    assert compose_file.is_file()
    compose = yaml.safe_load(compose_file.read_text(encoding="utf-8"))
    assert "prometheus" in compose["services"]
    assert "grafana" in compose["services"]
    assert any("9090:9090" in p for p in compose["services"]["prometheus"]["ports"])
    assert any("3000:3000" in p for p in compose["services"]["grafana"]["ports"])


def test_grafana_provisioning_and_dashboard_valid() -> None:
    """Vérifie la source Prometheus, le dashboard JSON (9 panneaux) et les 3 alertes."""
    ds_file = MONITORING_DIR / "grafana/provisioning/datasources/datasource.yml"
    dash_file = MONITORING_DIR / "grafana/dashboards/medstream_monitoring.json"
    alerts_file = MONITORING_DIR / "grafana/provisioning/alerting/alerts.yml"

    ds_cfg = yaml.safe_load(ds_file.read_text(encoding="utf-8"))
    assert ds_cfg["datasources"][0]["uid"] == "prometheus"
    assert ds_cfg["datasources"][0]["url"] == "http://prometheus:9090"

    dashboard = json.loads(dash_file.read_text(encoding="utf-8"))
    assert dashboard["uid"] == "medstream-prod-monitoring"
    assert len(dashboard["panels"]) == 9

    alerts = yaml.safe_load(alerts_file.read_text(encoding="utf-8"))
    rules = alerts["groups"][0]["rules"]
    assert len(rules) == 3
    rule_uids = {rule["uid"] for rule in rules}
    assert rule_uids == {
        "medstream-alert-target-down",
        "medstream-alert-high-latency",
        "medstream-alert-http-5xx",
    }
