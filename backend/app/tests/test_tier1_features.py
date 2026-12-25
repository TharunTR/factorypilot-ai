"""Tests for Tier-1 owner-value features: Shift Handover Briefing (105B+Bulbul) & CSV Export."""

import httpx
from fastapi.testclient import TestClient

from app.api.ai import get_llm_service, get_tts_service
from app.core.config import Settings
from app.integrations.sarvam import BulbulTTSService, SarvamHTTPClient, SarvamLLMService
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, get_store


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _mock_settings() -> Settings:
    return Settings(sarvam_api_key="test-fake-key", sarvam_max_retries=0)


def test_shift_briefing_uses_cache_and_falls_back_cleanly() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    calls = {"llm": 0, "tts": 0}

    def llm_ok(_req: httpx.Request) -> httpx.Response:
        calls["llm"] += 1
        return httpx.Response(
            200,
            json={
                "id": "b-1",
                "choices": [{"message": {"content": "One open work order awaits approval."}}],
            },
        )

    def tts_ok(_req: httpx.Request) -> httpx.Response:
        calls["tts"] += 1
        return httpx.Response(200, json={"request_id": "t-1", "audios": ["AA=="]})

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(llm_ok))
    )
    app.dependency_overrides[get_tts_service] = lambda: BulbulTTSService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(tts_ok))
    )
    try:
        client = TestClient(app)
        op_hdr = _login(client, "operator@demo.factory")
        sup_hdr = _login(client, "supervisor@demo.factory")

        # RBAC: Operator cannot request owner briefing
        assert (
            client.post(
                "/api/v1/analytics/shift-briefing",
                headers=op_hdr,
                json={"language_code": "en-IN"},
            ).status_code
            == 403
        )

        r1 = client.post(
            "/api/v1/analytics/shift-briefing",
            headers=sup_hdr,
            json={"language_code": "en-IN", "include_audio": True},
        )
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["llm_cache_hit"] is False
        assert b1["tts_cache_hit"] is False
        assert b1["audio_base64"] == "AA=="

        # Repeat briefing with identical live state hits BOTH caches (0 extra API spend)
        r2 = client.post(
            "/api/v1/analytics/shift-briefing",
            headers=sup_hdr,
            json={"language_code": "en-IN", "include_audio": True},
        )
        b2 = r2.json()
        assert b2["llm_cache_hit"] is True
        assert b2["tts_cache_hit"] is True
        assert calls == {"llm": 1, "tts": 1}

        # Failing LLM uses factual deterministic fallback cleanly
        def llm_fail(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(503, json={"error": {"message": "down", "code": "down"}})

        app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
            SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(llm_fail))
        )
        r3 = client.post(
            "/api/v1/analytics/shift-briefing",
            headers=sup_hdr,
            json={"language_code": "hi-IN", "include_audio": False},
        )
        assert r3.status_code == 200
        assert r3.json()["llm_fallback_used"] is True
        assert "शिफ्ट" in r3.json()["summary_text"]
    finally:
        app.dependency_overrides.clear()


def test_maintenance_csv_export_neutralizes_formula_injection() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        op_hdr = _login(client, "operator@demo.factory")
        admin_hdr = _login(client, "admin@demo.factory")

        client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-csv-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "=HYPERLINK(\"http://evil\") CNC-04 leak",
                "reported_symptoms": ["leak"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        )

        # Operator forbidden from bulk CSV export
        assert client.get("/api/v1/analytics/export-csv", headers=op_hdr).status_code == 403

        csv_res = client.get("/api/v1/analytics/export-csv", headers=admin_hdr)
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]
        text = csv_res.text
        assert "work_order_id,machine_code,status" in text
        assert "'=HYPERLINK" in text
    finally:
        app.dependency_overrides.clear()
