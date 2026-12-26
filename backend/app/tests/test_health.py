"""Smoke tests for health, readiness, and API status endpoints (no database)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "FactoryPilot AI"
    assert "X-Request-ID" in response.headers


def test_readiness_endpoint_reports_in_memory_mode() -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["storage_mode"] == "in_memory"
    assert payload["database"] == "deferred"
    assert isinstance(payload["sarvam_configured"], bool)


def test_api_v1_status_exposes_configured_models_without_secrets() -> None:
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["storage_mode"] == "in_memory"
    assert payload["models"] == {
        "stt": "saaras:v4",
        "llm": "sarvam-105b",
        "tts": "bulbul:v4-flash",
        "vision": "sarvam-vision-v1",
        "embeddings": "embeddinggemma-2",
        "translate": "mayura:v1",
        "prism": "sarvam-prism",
    }
    assert "sarvam_api_key" not in payload
