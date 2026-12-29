"""Tests for Production Recovery, Quality Holds, Unified Ops, Knowledge & Operator Warnings."""

from datetime import timedelta

import httpx
from fastapi.testclient import TestClient

from app.api.ai import get_llm_service
from app.api.intelligence import get_embedding_service
from app.core.config import Settings
from app.integrations.sarvam import (
    EmbeddingGemmaService,
    SarvamHTTPClient,
    SarvamLLMService,
)
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, get_store, utc_now


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_recovery_coordinator_tracks_repair_separately_from_production_resume() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        sup = _login(client, "supervisor@demo.factory")
        tech = _login(client, "technician@demo.factory")

        wo_id = client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "rcv-wo-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "CNC-04 spindle stopped",
                "reported_symptoms": ["spindle stopped"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        ).json()["work_order"]["id"]

        client.post(
            f"/api/v1/work-orders/{wo_id}/submit",
            headers=op,
            json={"confirm_original_reviewed": True},
        )
        client.post(
            f"/api/v1/work-orders/{wo_id}/review",
            headers=sup,
            json={"decision": "APPROVE"},
        )
        client.post(
            f"/api/v1/work-orders/{wo_id}/assign",
            headers=sup,
            json={"technician_id": "usr-tech-1"},
        )
        client.post(f"/api/v1/work-orders/{wo_id}/accept", headers=tech)
        client.post(
            f"/api/v1/work-orders/{wo_id}/complete",
            headers=tech,
            json={"work_performed_summary": "Replaced spindle bearing"},
        )

        # Simulate breakdown 90 min ago, repair finished 30 min ago
        now = utc_now()
        store.work_orders[wo_id].created_at = now - timedelta(minutes=90)
        store.work_orders[wo_id].completed_at = now - timedelta(minutes=30)

        # Operator forbidden from managing recovery tracker
        assert (
            client.post(
                "/api/v1/ops-recovery/recovery",
                headers=op,
                json={"work_order_id": wo_id},
            ).status_code
            == 403
        )

        rec = client.post(
            "/api/v1/ops-recovery/recovery",
            headers=sup,
            json={
                "work_order_id": wo_id,
                "affected_job_codes": ["PO-2026-104"],
                "initial_blockers": [
                    {
                        "category": "MATERIAL",
                        "description": "Waiting for EN8 bar stock",
                        "owner_name": "Stores Lead",
                    }
                ],
            },
        ).json()
        assert rec["status"] == "BLOCKED_AFTER_REPAIR"
        assert rec["open_blocker_count"] == 1
        rec_id = rec["id"]
        blk_id = rec["blockers"][0]["id"]

        # Resume blocked while blocker is OPEN (409)
        assert (
            client.post(
                f"/api/v1/ops-recovery/recovery/{rec_id}/resume",
                headers=sup,
                json={"notes": "Trying early resume"},
            ).status_code
            == 409
        )

        # Resolve blocker -> resume succeeds & calculates separate durations
        client.patch(
            f"/api/v1/ops-recovery/recovery/{rec_id}/blockers/{blk_id}",
            headers=sup,
            json={"status": "RESOLVED", "resolution_note": "Material delivered"},
        )
        resumed = client.post(
            f"/api/v1/ops-recovery/recovery/{rec_id}/resume",
            headers=sup,
            json={"notes": "Line running"},
        ).json()
        assert resumed["status"] == "PRODUCTION_RESUMED"
        assert resumed["repair_duration_minutes"] >= 59.0
        assert resumed["post_repair_recovery_delay_minutes"] >= 29.0
        assert resumed["total_breakdown_to_recovery_minutes"] >= 89.0
    finally:
        app.dependency_overrides.clear()


def test_quality_hold_blocks_incomplete_release_and_unified_ops_and_warnings() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_embedding_service] = lambda: EmbeddingGemmaService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(503, json={"error": {"message": "down"}})
            ),
        )
    )
    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(503, json={"error": {"message": "down"}})
            ),
        )
    )
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        sup = _login(client, "supervisor@demo.factory")

        # Reject invalid qty sum > inspected_qty
        bad_q = client.post(
            "/api/v1/ops-recovery/quality-holds",
            headers=sup,
            json={
                "job_code": "PO-104",
                "product_name": "Flange",
                "hold_reason": "Check",
                "inspected_qty": 10,
                "accepted_qty": 8,
                "rework_qty": 3,
                "rejected_qty": 1,
            },
        )
        assert bad_q.status_code == 400

        hold = client.post(
            "/api/v1/ops-recovery/quality-holds",
            headers=sup,
            json={
                "job_code": "PO-104",
                "product_name": "Flange",
                "hold_reason": "Missing CMM sheet",
                "inspected_qty": 100,
                "accepted_qty": 95,
                "rework_qty": 3,
                "rejected_qty": 2,
                "required_docs": ["Dimension Report", "Supervisor Sign-Off"],
            },
        ).json()
        assert hold["status"] == "HOLD"
        assert len(hold["missing_docs"]) == 2
        hid = hold["id"]

        # Release blocked while docs missing (409)
        assert (
            client.post(
                f"/api/v1/ops-recovery/quality-holds/{hid}/release",
                headers=sup,
                json={"release_notes": "Ship now"},
            ).status_code
            == 409
        )

        # Complete all docs -> READY_FOR_RELEASE -> RELEASED
        ready = client.patch(
            f"/api/v1/ops-recovery/quality-holds/{hid}",
            headers=sup,
            json={
                "docs": [
                    {"doc_name": "Dimension Report", "completed": True},
                    {"doc_name": "Supervisor Sign-Off", "completed": True},
                ]
            },
        ).json()
        assert ready["status"] == "READY_FOR_RELEASE"
        released = client.post(
            f"/api/v1/ops-recovery/quality-holds/{hid}/release",
            headers=sup,
            json={"release_notes": "Approved for dispatch"},
        ).json()
        assert released["status"] == "RELEASED"

        # Operator logs 2 pre-breakdown warning observations -> pattern_alert=True
        client.post(
            "/api/v1/ops-recovery/observations",
            headers=op,
            json={
                "machine_id": "mch-cnc-04",
                "observation_type": "VIBRATION",
                "symptom_text": "Slight spindle vibration at high RPM",
                "input_mode": "VOICE",
                "perceived_severity": "MEDIUM",
            },
        )
        obs2 = client.post(
            "/api/v1/ops-recovery/observations",
            headers=op,
            json={
                "machine_id": "mch-cnc-04",
                "observation_type": "VIBRATION",
                "symptom_text": "Spindle vibration louder in Shift B",
                "input_mode": "TEXT",
                "perceived_severity": "HIGH",
            },
        ).json()
        assert obs2["pattern_alert"] is True
        assert obs2["pattern_count_on_machine"] == 2

        # Convert warning observation into a human-reviewed inspection work order
        insp_wo = client.post(
            f"/api/v1/ops-recovery/observations/{obs2['id']}/create-inspection",
            headers=sup,
        )
        assert insp_wo.status_code == 200
        assert insp_wo.json()["status"] == "PENDING_APPROVAL"

        # Unified Ops report & Knowledge investigation both succeed
        uni = client.get("/api/v1/ops-recovery/unified-report", headers=sup).json()
        assert len(uni["machines"]) == 4
        assert uni["total_operator_warnings"] == 2

        inv = client.post(
            "/api/v1/ops-recovery/knowledge-investigate",
            headers=sup,
            json={"symptom_query": "spindle vibration"},
        ).json()
        assert inv["repeated_failure_count"] >= 1
    finally:
        app.dependency_overrides.clear()
