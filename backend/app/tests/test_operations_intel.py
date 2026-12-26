"""Tests for Inflation/Margin Shield, Inventory & Production Risk, and Customer Trends."""

import httpx
from fastapi.testclient import TestClient

from app.api.intelligence import get_prism_service
from app.core.config import Settings
from app.integrations.sarvam import SarvamHTTPClient, SarvamPrismService
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, get_store
from app.schemas.operations_intel import StockHealth
from app.services.operations_math import compute_cost_metrics, compute_inventory_metrics


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_inflation_and_inventory_deterministic_math() -> None:
    cm = compute_cost_metrics(
        baseline_unit_cost_inr=100.0,
        current_unit_cost_inr=115.0,
        monthly_volume=1000.0,
        current_selling_price_inr=140.0,
        target_margin_percent=25.0,
    )
    assert cm["unit_delta_inr"] == 15.0
    assert cm["inflation_percent"] == 15.0
    assert cm["monthly_cost_impact_inr"] == 15000.0
    assert cm["suggested_selling_price_inr"] == 153.33
    assert cm["pass_through_increase_inr"] == 13.33
    assert cm["severity"] == "HIGH"

    shortage = compute_inventory_metrics(
        on_hand_qty=4,
        reorder_point=10,
        unit_cost_inr=500,
        avg_daily_usage=1.0,
        lead_time_days=7,
    )
    assert shortage["stock_health"] == StockHealth.CRITICAL_SHORTAGE
    assert shortage["days_of_cover"] == 4.0
    assert shortage["recommended_order_qty"] == 17.0

    excess = compute_inventory_metrics(
        on_hand_qty=200,
        reorder_point=10,
        unit_cost_inr=100,
        avg_daily_usage=1.0,
        lead_time_days=5,
    )
    assert excess["stock_health"] == StockHealth.EXCESS_STOCK
    assert excess["recommended_order_qty"] == 0.0


def test_ops_apis_cross_link_breakdown_and_shortage_to_at_risk_job() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    prism_calls = 0

    def prism_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal prism_calls
        prism_calls += 1
        return httpx.Response(
            200,
            json={
                "model": "sarvam-prism",
                "answers": {
                    "sentiment": {
                        "choice": "negative",
                        "confidence": 0.92,
                        "probabilities": {"negative": 0.93, "neutral": 0.05, "positive": 0.02},
                    },
                    "topic": {
                        "choice": "quality_defect",
                        "confidence": 0.89,
                        "probabilities": {"quality_defect": 0.9, "delivery_speed": 0.1},
                    },
                    "action_signal": {
                        "choice": "quality_review",
                        "confidence": 0.91,
                        "probabilities": {"quality_review": 0.92, "monitor": 0.08},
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
        op_hdr = _login(client, "operator@demo.factory")
        admin_hdr = _login(client, "admin@demo.factory")

        # RBAC: Operator forbidden from executive ops APIs
        assert client.get("/api/v1/ops/inflation", headers=op_hdr).status_code == 403
        assert client.get("/api/v1/ops/inventory", headers=op_hdr).status_code == 403
        assert client.get("/api/v1/ops/trends", headers=op_hdr).status_code == 403

        # Open a breakdown on CNC-04
        client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-job-risk-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "CNC-04 chatter noise",
                "reported_symptoms": ["chatter"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        )

        # Add a critical shortage SKU
        sku_res = client.post(
            "/api/v1/ops/inventory/items",
            headers=admin_hdr,
            json={
                "sku": "BRG-6205",
                "name": "Spindle Bearing 6205",
                "category": "SPARE_PART",
                "on_hand_qty": 1,
                "reorder_point": 5,
                "unit_cost_inr": 800,
                "avg_daily_usage": 0.5,
                "lead_time_days": 10,
            },
        )
        assert sku_res.status_code == 201
        assert sku_res.json()["stock_health"] == "CRITICAL_SHORTAGE"

        # Add production job tied to BOTH CNC-04 and BRG-6205 -> must be AT_RISK with 2 reasons!
        job_res = client.post(
            "/api/v1/ops/jobs",
            headers=admin_hdr,
            json={
                "job_code": "PO-101",
                "product_name": "Shaft Flange",
                "machine_id": "mch-cnc-04",
                "target_qty": 200,
                "due_date": "2026-12-29",
                "required_skus": ["BRG-6205"],
            },
        )
        assert job_res.status_code == 201
        job = job_res.json()
        assert job["risk_status"] == "AT_RISK"
        assert len(job["risk_reasons"]) == 2

        # Add inflation cost line
        cost_res = client.post(
            "/api/v1/ops/inflation/items",
            headers=admin_hdr,
            json={
                "item_name": "Steel Bar",
                "category": "RAW_MATERIAL",
                "baseline_unit_cost_inr": 80,
                "current_unit_cost_inr": 92,
                "monthly_volume": 500,
                "current_selling_price_inr": 120,
                "target_margin_percent": 25,
            },
        )
        assert cost_res.status_code == 201
        assert cost_res.json()["monthly_cost_impact_inr"] == 6000.0

        # Customer feedback -> negative quality_defect alert + cached on repeat
        for _ in range(2):
            fb = client.post(
                "/api/v1/ops/trends/feedback",
                headers=admin_hdr,
                json={
                    "product_name": "Shaft Flange",
                    "channel": "ECOMMERCE",
                    "text": "Bad finish and vibration defect",
                },
            )
            assert fb.status_code == 201
        assert prism_calls == 1
        trends = client.get("/api/v1/ops/trends", headers=admin_hdr).json()
        assert len(trends["negative_quality_alerts"]) == 2
    finally:
        app.dependency_overrides.clear()
