"""Regression tests for Step 1 security, multi-factory isolation, and calculation fixes."""

import json

import httpx
from fastapi.testclient import TestClient

from app.api.ai import get_llm_service
from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.integrations.sarvam import SarvamHTTPClient, SarvamLLMService
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store
from app.schemas.domain import UserRole


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _add_factory2_admin(store: InMemoryFactoryStore) -> None:
    user = UserRecord(
        id="usr-admin-f2",
        factory_id="FAC-02",
        email="admin2@other.factory",
        full_name="Factory 2 Admin",
        password_hash=hash_password("factorypilot-demo"),
        role=UserRole.FACTORY_ADMIN,
        preferred_language="en-IN",
    )
    store.users[user.id] = user
    store.users_by_email[user.email] = user.id


def test_multi_factory_isolation_on_ops_and_command_center() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    _add_factory2_admin(store)
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        admin1 = _login(client, "admin@demo.factory")
        admin2 = _login(client, "admin2@other.factory")

        # Create records in FAC-01
        inv1 = client.post(
            "/api/v1/ops/inventory/items",
            headers=admin1,
            json={
                "sku": "BRG-6205",
                "name": "Spindle Bearing 6205",
                "category": "SPARE_PART",
                "on_hand_qty": 2,
                "reorder_point": 6,
                "unit_cost_inr": 850,
                "avg_daily_usage": 0.5,
                "lead_time_days": 10,
            },
        )
        assert inv1.status_code == 201
        inv1_id = inv1.json()["id"]

        client.post(
            "/api/v1/ops/inflation/items",
            headers=admin1,
            json={
                "item_name": "Steel Bar FAC1",
                "category": "RAW_MATERIAL",
                "baseline_unit_cost_inr": 80,
                "current_unit_cost_inr": 95,
                "monthly_volume": 100,
            },
        )
        client.post(
            "/api/v1/ops/trends/feedback",
            headers=admin1,
            json={
                "product_name": "Flange FAC1",
                "channel": "DIRECT",
                "text": "Good finish on FAC1 batch",
            },
        )

        # FAC-02 cannot see FAC-01 records, cannot update FAC-01 SKU, and can reuse SKU code!
        assert client.get("/api/v1/ops/inventory", headers=admin2).json()["total_items"] == 0
        assert client.get("/api/v1/ops/inflation", headers=admin2).json()["item_count"] == 0
        assert client.get("/api/v1/ops/trends", headers=admin2).json()["total_reviews"] == 0
        assert client.get("/api/v1/command-center", headers=admin2).json()["domains"][
            "inventory"
        ]["total_skus"] == 0
        assert (
            client.patch(
                f"/api/v1/ops/inventory/items/{inv1_id}",
                headers=admin2,
                json={"on_hand_qty": 99},
            ).status_code
            == 404
        )
        inv2 = client.post(
            "/api/v1/ops/inventory/items",
            headers=admin2,
            json={
                "sku": "BRG-6205",
                "name": "FAC-02 Bearing",
                "category": "SPARE_PART",
                "on_hand_qty": 10,
                "reorder_point": 2,
                "unit_cost_inr": 900,
            },
        )
        assert inv2.status_code == 201
        assert inv2.json()["factory_id"] == "FAC-02"
    finally:
        app.dependency_overrides.clear()


def test_command_center_dedupes_po_exposure_and_scopes_critical_risk() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        admin = _login(client, "admin@demo.factory")

        inv = client.post(
            "/api/v1/ops/inventory/items",
            headers=admin,
            json={
                "sku": "BRG-6205",
                "name": "Spindle Bearing 6205",
                "category": "SPARE_PART",
                "on_hand_qty": 1,
                "reorder_point": 5,
                "unit_cost_inr": 1000,
                "avg_daily_usage": 0.5,
                "lead_time_days": 10,
            },
        ).json()
        expected_po = inv["estimated_po_cost_inr"]

        # Unrelated open WO without linking BRG-6205 -> ELEVATED (not CRITICAL)
        client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "cc-unrelated-1",
                "machine_id": "mch-lathe-01",
                "original_report_text": "Belt squeaking",
                "reported_symptoms": ["squeak"],
                "reported_operating_status": "RUNNING_DEGRADED",
                "run_ai_extraction": False,
            },
        )
        cc_unlinked = client.get("/api/v1/command-center", headers=admin).json()
        assert cc_unlinked["overall_risk_level"] == "ELEVATED"

        # Two WOs sharing the same short SKU -> PO exposure must be counted ONCE,
        # and distinct at-risk production job must be counted ONCE!
        client.post(
            "/api/v1/ops/jobs",
            headers=admin,
            json={
                "job_code": "PO-UNIQ-1",
                "product_name": "Shaft",
                "machine_id": "mch-cnc-04",
                "target_qty": 100,
                "due_date": "2026-12-30",
                "required_skus": ["BRG-6205"],
            },
        )
        for idx in (1, 2):
            client.post(
                "/api/v1/work-orders",
                headers=op,
                json={
                    "idempotency_key": f"cc-shared-{idx}",
                    "machine_id": "mch-cnc-04",
                    "original_report_text": f"Bearing noise report {idx}",
                    "reported_symptoms": ["noise"],
                    "reported_operating_status": "STOPPED",
                    "required_part_skus": ["BRG-6205"],
                    "run_ai_extraction": False,
                },
            )
        cc = client.get("/api/v1/command-center", headers=admin).json()
        assert cc["overall_risk_level"] == "CRITICAL"
        assert cc["domains"]["inventory"]["estimated_po_exposure_inr"] == expected_po
        assert cc["domains"]["market_intelligence"]["at_risk_production_jobs"] == 1
    finally:
        app.dependency_overrides.clear()


def test_explicit_priority_preserved_and_parts_stock_validated_and_reverted() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")

    def llm_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "prio-1",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "machine_code_candidate": "CNC-04",
                                    "reported_symptoms": ["noise"],
                                    "reported_operating_status": "STOPPED",
                                    "context_notes": None,
                                    "proposed_priority": "LOW",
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

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(llm_handler),
        )
    )
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        sup = _login(client, "supervisor@demo.factory")
        tech = _login(client, "technician@demo.factory")
        admin = _login(client, "admin@demo.factory")

        client.post(
            "/api/v1/ops/inventory/items",
            headers=admin,
            json={
                "sku": "SEAL-01",
                "name": "Oil Seal 01",
                "category": "SPARE_PART",
                "on_hand_qty": 2,
                "reorder_point": 1,
                "unit_cost_inr": 250,
            },
        )

        # Operator explicitly passes MEDIUM (same as default) -> AI must NOT overwrite with LOW!
        wo = client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "prio-keep-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "Spindle noise stopped",
                "reported_symptoms": ["noise"],
                "reported_operating_status": "STOPPED",
                "proposed_priority": "MEDIUM",
                "run_ai_extraction": True,
            },
        ).json()["work_order"]
        assert wo["proposed_priority"] == "MEDIUM"
        wo_id = wo["id"]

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

        # Insufficient stock rejected atomically (409) and qty untouched
        bad = client.post(
            f"/api/v1/work-orders/{wo_id}/complete",
            headers=tech,
            json={
                "work_performed_summary": "Tried using 3 seals",
                "parts_used": [{"sku": "SEAL-01", "qty": 3}],
            },
        )
        assert bad.status_code == 409
        assert client.get("/api/v1/ops/inventory", headers=admin).json()["items"][0][
            "on_hand_qty"
        ] == 2.0

        # Valid deduction succeeds (2 -> 1)
        ok = client.post(
            f"/api/v1/work-orders/{wo_id}/complete",
            headers=tech,
            json={
                "work_performed_summary": "Replaced 1 oil seal",
                "parts_used": [{"sku": "SEAL-01", "qty": 1}],
            },
        )
        assert ok.status_code == 200
        assert client.get("/api/v1/ops/inventory", headers=admin).json()["items"][0][
            "on_hand_qty"
        ] == 1.0

        # SEND_BACK reverts deducted qty (1 -> 2) so re-completion won't double-deduct
        client.post(
            f"/api/v1/work-orders/{wo_id}/verify",
            headers=sup,
            json={"decision": "SEND_BACK", "verification_notes": "Check leak again"},
        )
        assert client.get("/api/v1/ops/inventory", headers=admin).json()["items"][0][
            "on_hand_qty"
        ] == 2.0
    finally:
        app.dependency_overrides.clear()


def test_token_claim_mismatch_rejected() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        # Token claims FAC-99 while usr-operator-1 belongs to FAC-01
        bad_token, _ = create_access_token(
            user_id="usr-operator-1", factory_id="FAC-99", role="OPERATOR"
        )
        res = client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_token}"}
        )
        assert res.status_code == 401
    finally:
        app.dependency_overrides.clear()
