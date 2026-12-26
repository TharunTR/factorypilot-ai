"""End-to-end test for the full connected Command Center causal chain."""

import httpx
from fastapi.testclient import TestClient

from app.api.intelligence import get_prism_service
from app.core.config import Settings
from app.integrations.sarvam import SarvamHTTPClient, SarvamPrismService
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, get_store


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_full_connected_causal_chain_and_part_deduction() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")

    def prism_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "sarvam-prism",
                "answers": {
                    "sentiment": {
                        "choice": "negative",
                        "confidence": 0.94,
                        "probabilities": {"negative": 0.95, "neutral": 0.03, "positive": 0.02},
                    },
                    "topic": {
                        "choice": "quality_defect",
                        "confidence": 0.91,
                        "probabilities": {"quality_defect": 0.92, "delivery_speed": 0.08},
                    },
                    "action_signal": {
                        "choice": "quality_review",
                        "confidence": 0.93,
                        "probabilities": {"quality_review": 0.94, "monitor": 0.06},
                    },
                },
            },
        )

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_prism_service] = lambda: SarvamPrismService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake-key", sarvam_max_retries=0),
            transport=httpx.MockTransport(prism_handler),
        )
    )
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        sup = _login(client, "supervisor@demo.factory")
        tech = _login(client, "technician@demo.factory")
        admin = _login(client, "admin@demo.factory")

        # Operator forbidden from management Command Center
        assert client.get("/api/v1/command-center", headers=op).status_code == 403

        # 1. Admin configures CNC-04 downtime rate, supplier inflation line, short SKU & job
        client.patch(
            "/api/v1/machines/mch-cnc-04",
            headers=admin,
            json={"downtime_cost_per_hour_inr": 1800.0},
        )
        client.post(
            "/api/v1/ops/inflation/items",
            headers=admin,
            json={
                "item_name": "Spindle Bearing Supplier Sheet",
                "category": "RAW_MATERIAL",
                "supplier_name": "Apex Bearings",
                "baseline_unit_cost_inr": 750,
                "current_unit_cost_inr": 850,
                "monthly_volume": 20,
            },
        )
        inv_res = client.post(
            "/api/v1/ops/inventory/items",
            headers=admin,
            json={
                "sku": "BRG-6205",
                "name": "Spindle Bearing 6205",
                "category": "SPARE_PART",
                "supplier_name": "Apex Bearings",
                "on_hand_qty": 2,
                "reorder_point": 6,
                "unit_cost_inr": 850,
                "avg_daily_usage": 0.5,
                "lead_time_days": 10,
            },
        )
        assert inv_res.json()["stock_health"] == "CRITICAL_SHORTAGE"

        client.post(
            "/api/v1/ops/jobs",
            headers=admin,
            json={
                "job_code": "PO-2026-104",
                "product_name": "Auto Shaft Flange",
                "machine_id": "mch-cnc-04",
                "target_qty": 500,
                "due_date": "2026-12-29",
                "required_skus": ["BRG-6205"],
            },
        )

        # 2. Customer complains about Auto Shaft Flange chatter marks
        client.post(
            "/api/v1/ops/trends/feedback",
            headers=admin,
            json={
                "product_name": "Auto Shaft Flange",
                "channel": "DEALER",
                "text": "Chatter marks on two flanges",
            },
        )

        # 3. Operator reports CNC-04 breakdown referencing BRG-6205
        wo = client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "chain-wo-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "CNC-04 spindle bearing noise",
                "reported_symptoms": ["bearing noise"],
                "reported_operating_status": "STOPPED",
                "required_part_skus": ["BRG-6205"],
                "run_ai_extraction": False,
            },
        ).json()["work_order"]
        wo_id = wo["id"]

        client.post(
            f"/api/v1/work-orders/{wo_id}/submit",
            headers=op,
            json={"confirm_original_reviewed": True},
        )

        # 4. Command Center shows FULL connected chain
        cc = client.get("/api/v1/command-center", headers=admin).json()
        assert cc["overall_risk_level"] == "CRITICAL"
        chain = cc["chains"][0]
        assert chain["work_order_id"] == wo_id
        assert chain["spare_parts"][0]["sku"] == "BRG-6205"
        assert chain["procurement_impact"]["estimated_po_cost_inr"] > 0
        assert len(chain["procurement_impact"]["inflation_alerts"]) == 1
        assert chain["production_impact"][0]["job_code"] == "PO-2026-104"
        assert chain["customer_signals"][0]["topic"] == "quality_defect"
        assert len(chain["recommended_actions"]) >= 4

        # 5. Technician completes repair consuming 1 x BRG-6205 -> inventory auto-deducts!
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
        comp = client.post(
            f"/api/v1/work-orders/{wo_id}/complete",
            headers=tech,
            json={
                "work_performed_summary": "Replaced worn spindle bearing 6205",
                "parts_used": [{"sku": "BRG-6205", "qty": 1}],
            },
        )
        assert comp.status_code == 200
        updated_inv = client.get("/api/v1/ops/inventory", headers=admin).json()["items"][0]
        assert updated_inv["on_hand_qty"] == 1.0
        audits = client.get("/api/v1/audit-events", headers=admin).json()
        assert any(a["event_type"] == "SPARE_PART_CONSUMED" for a in audits)
    finally:
        app.dependency_overrides.clear()
