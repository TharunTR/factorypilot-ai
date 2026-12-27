"""Tests for Breakdown-to-Resolution workflow, RBAC, audit, and cost-saving features."""

import json

import httpx
from fastapi.testclient import TestClient

from app.api.ai import get_llm_service, get_stt_service, get_tts_service
from app.core.config import Settings
from app.integrations.sarvam import (
    BulbulTTSService,
    SaarasSTTService,
    SarvamHTTPClient,
    SarvamLLMService,
)
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, get_store


def _fresh_store() -> InMemoryFactoryStore:
    return InMemoryFactoryStore(demo_password="factorypilot-demo")


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _mock_settings() -> Settings:
    return Settings(
        sarvam_api_key="test-fake-key",
        sarvam_max_retries=0,
    )


def test_full_breakdown_workflow_rbac_and_downtime_cost() -> None:
    store = _fresh_store()
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)

        # Unauthenticated rejected
        assert client.get("/api/v1/work-orders").status_code == 401

        op_hdr = _login(client, "operator@demo.factory")
        sup_hdr = _login(client, "supervisor@demo.factory")
        tech_hdr = _login(client, "technician@demo.factory")
        admin_hdr = _login(client, "admin@demo.factory")

        # Admin configures machine downtime rate (INR/hr)
        rate_res = client.patch(
            "/api/v1/machines/mch-cnc-04",
            headers=admin_hdr,
            json={"downtime_cost_per_hour_inr": 1500.0},
        )
        assert rate_res.status_code == 200
        assert rate_res.json()["downtime_cost_per_hour_inr"] == 1500.0

        # Operator creates incomplete voice report -> NEEDS_CLARIFICATION
        create_res = client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-flow-001",
                "machine_id": None,
                "original_report_text": "Spindle vibration high on floor",
                "input_mode": "VOICE",
                "transcript_raw": "Spindle vibration high on floor",
                "run_ai_extraction": False,
            },
        )
        assert create_res.status_code == 201
        wo = create_res.json()["work_order"]
        wo_id = wo["id"]
        assert wo["status"] == "NEEDS_CLARIFICATION"

        # Duplicate idempotency key prevented!
        dup_res = client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-flow-001",
                "original_report_text": "Spindle vibration high on floor",
                "run_ai_extraction": False,
            },
        )
        assert dup_res.status_code == 201
        assert dup_res.json()["duplicate_submission_prevented"] is True
        assert dup_res.json()["work_order"]["id"] == wo_id

        # Transcript correction preserves transcript_raw immutably
        corr_res = client.patch(
            f"/api/v1/work-orders/{wo_id}/transcript",
            headers=op_hdr,
            json={"transcript_corrected": "CNC-04 spindle vibration high"},
        )
        assert corr_res.status_code == 200
        assert corr_res.json()["transcript_raw"] == "Spindle vibration high on floor"
        assert corr_res.json()["transcript_corrected"] == "CNC-04 spindle vibration high"

        # Clarification supplies missing fields -> DRAFT
        clar_res = client.post(
            f"/api/v1/work-orders/{wo_id}/clarify",
            headers=op_hdr,
            json={
                "machine_id": "mch-cnc-04",
                "reported_symptoms": ["vibration"],
                "reported_operating_status": "STOPPED",
                "answers": [{"question": "Which machine?", "answer": "CNC-04, stopped"}],
            },
        )
        assert clar_res.status_code == 200
        assert clar_res.json()["status"] == "DRAFT"

        # Operator confirms & submits -> PENDING_APPROVAL
        sub_res = client.post(
            f"/api/v1/work-orders/{wo_id}/submit",
            headers=op_hdr,
            json={"confirm_original_reviewed": True},
        )
        assert sub_res.status_code == 200
        assert sub_res.json()["status"] == "PENDING_APPROVAL"

        # RBAC: Operator CANNOT approve
        assert (
            client.post(
                f"/api/v1/work-orders/{wo_id}/review",
                headers=op_hdr,
                json={"decision": "APPROVE"},
            ).status_code
            == 403
        )

        # Second report on SAME machine triggers open-issue duplicate warning!
        second_res = client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-flow-002",
                "machine_id": "mch-cnc-04",
                "original_report_text": "CNC-04 vibration noticed in Shift B",
                "reported_symptoms": ["vibration"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        )
        assert second_res.status_code == 201
        assert wo_id in second_res.json()["work_order"]["duplicate_open_work_order_ids"]
        assert second_res.json()["open_issue_warning"] is not None

        # Supervisor approves -> assigns technician
        rev_res = client.post(
            f"/api/v1/work-orders/{wo_id}/review",
            headers=sup_hdr,
            json={"decision": "APPROVE", "reason": "Confirmed issue"},
        )
        assert rev_res.status_code == 200
        assert rev_res.json()["status"] == "APPROVED"

        asg_res = client.post(
            f"/api/v1/work-orders/{wo_id}/assign",
            headers=sup_hdr,
            json={"technician_id": "usr-tech-1"},
        )
        assert asg_res.status_code == 200
        assert asg_res.json()["status"] == "ASSIGNED"

        # Technician accepts -> logs progress -> requests completion
        assert (
            client.post(f"/api/v1/work-orders/{wo_id}/accept", headers=tech_hdr).json()["status"]
            == "IN_PROGRESS"
        )
        assert (
            client.post(
                f"/api/v1/work-orders/{wo_id}/progress",
                headers=tech_hdr,
                json={"note": "Inspected spindle bearing"},
            ).status_code
            == 200
        )
        comp_res = client.post(
            f"/api/v1/work-orders/{wo_id}/complete",
            headers=tech_hdr,
            json={"work_performed_summary": "Replaced worn spindle bearing"},
        )
        assert comp_res.status_code == 200
        assert comp_res.json()["status"] == "PENDING_VERIFICATION"

        # Technician CANNOT close
        assert (
            client.post(
                f"/api/v1/work-orders/{wo_id}/verify",
                headers=tech_hdr,
                json={"decision": "CLOSE", "verification_notes": "Self-close attempt"},
            ).status_code
            == 403
        )

        # Supervisor verifies & closes
        close_res = client.post(
            f"/api/v1/work-orders/{wo_id}/verify",
            headers=sup_hdr,
            json={"decision": "CLOSE", "verification_notes": "Verified run ok"},
        )
        assert close_res.status_code == 200
        closed = close_res.json()
        assert closed["status"] == "CLOSED"
        assert closed["downtime"]["total_downtime_minutes"] is not None
        assert closed["downtime"]["estimated_downtime_cost_inr"] is not None
        assert len(closed["status_history"]) >= 7

        # Operational summary reports real repeat-issue machine & dedup count
        summary = client.get("/api/v1/analytics/summary", headers=admin_hdr).json()
        assert summary["duplicate_submissions_prevented"] == 1
        assert summary["repeat_issue_machines"][0]["machine_code"] == "CNC-04"
        assert summary["repeat_issue_machines"][0]["work_order_count"] == 2
        assert summary["estimated_downtime_cost_inr"] is not None

        # Audit trail captured events
        audits = client.get("/api/v1/audit-events", headers=admin_hdr).json()
        event_types = {e["event_type"] for e in audits}
        assert "DUPLICATE_SUBMISSION_PREVENTED" in event_types
        assert "TRANSCRIPT_CORRECTED" in event_types
        assert "WORK_ORDER_STATUS_CHANGED" in event_types
    finally:
        app.dependency_overrides.clear()


def test_ai_cache_prevents_duplicate_sarvam_api_calls() -> None:
    store = _fresh_store()
    calls = {"llm": 0, "tts": 0, "stt": 0}

    def llm_handler(_req: httpx.Request) -> httpx.Response:
        calls["llm"] += 1
        return httpx.Response(
            200,
            json={
                "id": "llm-1",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "machine_code_candidate": "CNC-04",
                                    "reported_symptoms": ["noise"],
                                    "reported_operating_status": "STOPPED",
                                    "context_notes": None,
                                    "proposed_priority": "HIGH",
                                    "missing_fields": [],
                                    "clarification_questions": [],
                                    "uncertainty_flags": [],
                                }
                            )
                        }
                    }
                ],
            },
        )

    def tts_handler(_req: httpx.Request) -> httpx.Response:
        calls["tts"] += 1
        return httpx.Response(200, json={"request_id": "tts-1", "audios": ["AA=="]})

    def stt_handler(_req: httpx.Request) -> httpx.Response:
        calls["stt"] += 1
        return httpx.Response(
            200, json={"request_id": "stt-1", "transcript": "CNC-04 stop", "language_code": "en-IN"}
        )

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(llm_handler))
    )
    app.dependency_overrides[get_tts_service] = lambda: BulbulTTSService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(tts_handler))
    )
    app.dependency_overrides[get_stt_service] = lambda: SaarasSTTService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(stt_handler))
    )
    try:
        client = TestClient(app)
        op_hdr = _login(client, "operator@demo.factory")

        # Call extract twice with identical text
        for expected_hit in (False, True):
            r = client.post(
                "/api/v1/ai/extract",
                headers=op_hdr,
                json={"report_text": "CNC-04 noise stopped", "known_machines": ["CNC-04"]},
            )
            assert r.status_code == 200
            assert r.json()["cache_hit"] is expected_hit

        # Call speak twice with identical text
        for expected_hit in (False, True):
            r = client.post(
                "/api/v1/ai/speak",
                headers=op_hdr,
                json={"text": "Report saved", "language_code": "en-IN"},
            )
            assert r.status_code == 200
            assert r.json()["cache_hit"] is expected_hit

        # Call transcribe twice with identical audio bytes
        for expected_hit in (False, True):
            r = client.post(
                "/api/v1/ai/transcribe",
                headers=op_hdr,
                files={"file": ("clip.wav", b"RIFFsameaudio", "audio/wav")},
                data={"mode": "codemix"},
            )
            assert r.status_code == 200
            assert r.json()["cache_hit"] is expected_hit

        assert calls == {"llm": 1, "tts": 1, "stt": 1}

        usage = client.get("/api/v1/ai/usage", headers=op_hdr).json()
        assert usage["total_live_calls"] == 3
        assert usage["total_cache_hits"] == 3
        assert usage["cache_hit_rate_percent"] == 50.0
        assert usage["tts_characters_saved_by_cache"] == len("Report saved")
    finally:
        app.dependency_overrides.clear()


def test_manual_fallback_when_ai_fails_during_work_order_create() -> None:
    store = _fresh_store()

    def failing_llm(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"message": "down", "code": "upstream_down"}})

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(failing_llm))
    )
    try:
        client = TestClient(app)
        op_hdr = _login(client, "operator@demo.factory")
        res = client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-fallback-001",
                "machine_id": "mch-vmc-02",
                "original_report_text": "VMC-02 servo alarm, stopped",
                "reported_symptoms": ["servo alarm"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": True,
            },
        )
        assert res.status_code == 201
        wo = res.json()["work_order"]
        # Even though AI failed, operator's manual report succeeded as DRAFT!
        assert wo["status"] == "DRAFT"
        assert wo["extraction_status"] == "FAILED_MANUAL_FALLBACK"
    finally:
        app.dependency_overrides.clear()
