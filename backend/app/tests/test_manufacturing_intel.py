"""Tests for the 5 structured Manufacturing Intelligence capabilities."""

from datetime import timedelta

import httpx
from fastapi.testclient import TestClient

from app.api.ai import get_llm_service, get_tts_service
from app.api.intelligence import get_embedding_service, get_translate_service
from app.core.config import Settings
from app.core.security import hash_password
from app.integrations.sarvam import (
    BulbulTTSService,
    EmbeddingGemmaService,
    MayuraTranslateService,
    SarvamHTTPClient,
    SarvamLLMService,
)
from app.main import app
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store, utc_now
from app.schemas.domain import UserRole


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "factorypilot-demo"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_six_dept_impact_and_early_warnings_and_memory() -> None:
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
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        sup = _login(client, "supervisor@demo.factory")
        tech = _login(client, "technician@demo.factory")
        admin = _login(client, "admin@demo.factory")

        # Seed machine rate, short SKU, production job & cost line
        client.patch(
            "/api/v1/machines/mch-cnc-04",
            headers=admin,
            json={"downtime_cost_per_hour_inr": 1500.0},
        )
        client.post(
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
        client.post(
            "/api/v1/ops/jobs",
            headers=admin,
            json={
                "job_code": "PO-500",
                "product_name": "Auto Shaft Flange",
                "machine_id": "mch-cnc-04",
                "target_qty": 300,
                "due_date": "2026-12-30",
                "required_skus": ["BRG-6205"],
            },
        )

        # Create 3 spindle-related breakdowns with shortening intervals on CNC-04
        wo_ids: list[str] = []
        for idx in (1, 2, 3):
            res = client.post(
                "/api/v1/work-orders",
                headers=op,
                json={
                    "idempotency_key": f"ew-wo-{idx}",
                    "machine_id": "mch-cnc-04",
                    "original_report_text": f"CNC-04 spindle vibration complaint #{idx}",
                    "reported_symptoms": ["spindle vibration"],
                    "reported_operating_status": "STOPPED",
                    "required_part_skus": ["BRG-6205"],
                    "run_ai_extraction": False,
                },
            )
            assert res.status_code == 201
            wo_ids.append(res.json()["work_order"]["id"])

        # Backdate chronologically: gap1 = 10 days, gap2 = 2 days (shortening!)
        now = utc_now()
        store.work_orders[wo_ids[0]].created_at = now - timedelta(days=12)
        store.work_orders[wo_ids[1]].created_at = now - timedelta(days=2)
        store.work_orders[wo_ids[2]].created_at = now

        # Complete WO #1 so repair note appears in Factory Memory
        client.post(
            f"/api/v1/work-orders/{wo_ids[0]}/submit",
            headers=op,
            json={"confirm_original_reviewed": True},
        )
        client.post(
            f"/api/v1/work-orders/{wo_ids[0]}/review",
            headers=sup,
            json={"decision": "APPROVE"},
        )
        client.post(
            f"/api/v1/work-orders/{wo_ids[0]}/assign",
            headers=sup,
            json={"technician_id": "usr-tech-1"},
        )
        client.post(f"/api/v1/work-orders/{wo_ids[0]}/accept", headers=tech)
        client.post(
            f"/api/v1/work-orders/{wo_ids[0]}/complete",
            headers=tech,
            json={
                "work_performed_summary": "Replaced spindle bearing 6205 and balanced chuck",
                "parts_used": [{"sku": "BRG-6205", "qty": 1}],
            },
        )

        # 1. Connected 6-department impact report
        assert client.get("/api/v1/mfg-intel/impact-report", headers=op).status_code == 403
        imp_res = client.get(
            "/api/v1/mfg-intel/impact-report?machine_code=CNC-04", headers=admin
        )
        assert imp_res.status_code == 200
        imp = imp_res.json()
        assert len(imp["departments"]) == 6
        dept_names = {d["department"] for d in imp["departments"]}
        assert dept_names == {
            "maintenance",
            "inventory",
            "procurement",
            "production",
            "finance",
            "customer_operations",
        }

        # 2. Early warnings detect recurring symptom, shortening interval & repeated SKU
        ew_res = client.get("/api/v1/mfg-intel/early-warnings", headers=sup)
        assert ew_res.status_code == 200
        ew = ew_res.json()
        sig_types = {s["signal_type"] for s in ew["signals"]}
        assert "RECURRING_BREAKDOWNS" in sig_types
        assert "SHORTENING_INTERVAL" in sig_types
        assert "REPEATED_PART_CONSUMPTION" in sig_types
        assert "NOT real-time physical failure prediction" in ew["methodology_note"]

        # 3. Factory Memory retrieves repair notes + spare parts with keyword fallback
        mem_res = client.post(
            "/api/v1/mfg-intel/memory/ask",
            headers=sup,
            json={"question": "Have we experienced spindle vibration before?"},
        )
        assert mem_res.status_code == 200
        mem = mem_res.json()
        assert mem["fallback_used"] is True
        assert any(h["source_type"] == "repair_note" for h in mem["hits"])
        assert any(
            "Replaced spindle bearing" in (h["resolution_summary"] or "") for h in mem["hits"]
        )
    finally:
        app.dependency_overrides.clear()


def test_cost_consequence_simulator_deterministic_math_and_missing_rate() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        admin = _login(client, "admin@demo.factory")

        # Without machine hourly rate, missing_assumptions flags it honestly
        no_rate = client.post(
            "/api/v1/mfg-intel/simulate",
            headers=admin,
            json={
                "machine_id": "mch-cnc-04",
                "baseline_lead_time_days": 10,
                "baseline_unit_cost_inr": 850,
            },
        ).json()
        assert no_rate["hourly_rate_inr"] is None
        assert no_rate["recommended_option_id"] is None
        assert len(no_rate["missing_assumptions"]) >= 1

        # Configure rate -> compare Wait vs Alt Supplier vs Reroute
        client.patch(
            "/api/v1/machines/mch-cnc-04",
            headers=admin,
            json={"downtime_cost_per_hour_inr": 1000.0},
        )
        sim = client.post(
            "/api/v1/mfg-intel/simulate",
            headers=admin,
            json={
                "machine_id": "mch-cnc-04",
                "order_qty": 1,
                "operating_hours_per_day": 8,
                "baseline_lead_time_days": 10,
                "baseline_unit_cost_inr": 850,
                "alt_supplier_name": "Express Co",
                "alt_unit_cost_inr": 1500,
                "alt_lead_time_days": 2,
                "alt_shipping_cost_inr": 500,
                "alternate_machine_id": "mch-vmc-02",
                "changeover_hours": 4,
                "rescheduling_cost_inr": 1000,
            },
        ).json()
        by_id = {s["option_id"]: s for s in sim["scenarios"]}
        assert by_id["wait_existing_supplier"]["estimated_total_cost_inr"] == 80850.0
        assert by_id["alternative_supplier"]["estimated_total_cost_inr"] == 18000.0
        assert by_id["reroute_machine"]["estimated_total_cost_inr"] == 5000.0
        assert sim["recommended_option_id"] == "reroute_machine"
    finally:
        app.dependency_overrides.clear()


def test_multilingual_copilot_routing_rbac_tts_and_isolation() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    f2_admin = UserRecord(
        id="usr-admin-f2",
        factory_id="FAC-02",
        email="admin2@other.factory",
        full_name="Factory 2 Admin",
        password_hash=hash_password("factorypilot-demo"),
        role=UserRole.FACTORY_ADMIN,
        preferred_language="en-IN",
    )
    store.users[f2_admin.id] = f2_admin
    store.users_by_email[f2_admin.email] = f2_admin.id

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(503, json={"error": {"message": "down"}})
            ),
        )
    )
    app.dependency_overrides[get_tts_service] = lambda: BulbulTTSService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(200, json={"request_id": "tts-c1", "audios": ["AA=="]})
            ),
        )
    )
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        admin = _login(client, "admin@demo.factory")
        admin2 = _login(client, "admin2@other.factory")

        client.post(
            "/api/v1/ops/inventory/items",
            headers=admin,
            json={
                "sku": "BRG-6205",
                "name": "Spindle Bearing 6205",
                "category": "SPARE_PART",
                "on_hand_qty": 1,
                "reorder_point": 5,
                "unit_cost_inr": 850,
                "avg_daily_usage": 0.5,
                "lead_time_days": 10,
            },
        )

        # Admin gets low-stock tool answer + Kannada audio via fallback text + Bulbul TTS
        res = client.post(
            "/api/v1/mfg-intel/copilot",
            headers=admin,
            json={
                "query": "Which spare parts are running low?",
                "language_code": "kn-IN",
                "include_audio": True,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["tool_used"] == "low_stock_parts"
        assert body["data"]["shortage_count"] == 1
        assert body["audio_base64"] == "AA=="
        assert "BRG-6205" in body["sources"]

        # Operator asking financial question is downgraded safely away from financial_impact tool
        op_res = client.post(
            "/api/v1/mfg-intel/copilot",
            headers=op,
            json={"query": "What is the estimated financial impact of breakdowns?"},
        )
        assert op_res.status_code == 200
        assert op_res.json()["tool_used"] == "factory_memory"

        # FAC-02 cannot see FAC-01 low-stock SKU via Copilot
        f2_res = client.post(
            "/api/v1/mfg-intel/copilot",
            headers=admin2,
            json={"query": "Which spare parts are running low?"},
        )
        assert f2_res.status_code == 200
        assert f2_res.json()["data"]["shortage_count"] == 0
    finally:
        app.dependency_overrides.clear()


def test_action_dispatch_pack_rbac_translation_audio_and_isolation() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    f2_admin = UserRecord(
        id="usr-admin-f2",
        factory_id="FAC-02",
        email="admin2@other.factory",
        full_name="Factory 2 Admin",
        password_hash=hash_password("factorypilot-demo"),
        role=UserRole.FACTORY_ADMIN,
        preferred_language="en-IN",
    )
    store.users[f2_admin.id] = f2_admin
    store.users_by_email[f2_admin.email] = f2_admin.id

    def tr_handler(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "request_id": "tr-ap-1",
                "translated_text": "HI-DRAFT: BRG-6205 के लिए तुरंत कोटेशन भेजें।",
                "source_language_code": "en-IN",
            },
        )

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_translate_service] = lambda: MayuraTranslateService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(tr_handler),
        )
    )
    app.dependency_overrides[get_tts_service] = lambda: BulbulTTSService(
        SarvamHTTPClient(
            settings=Settings(sarvam_api_key="fake", sarvam_max_retries=0),
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(200, json={"request_id": "tts-ap-1", "audios": ["BB=="]})
            ),
        )
    )
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        admin = _login(client, "admin@demo.factory")
        admin2 = _login(client, "admin2@other.factory")

        # Operator forbidden from generating vendor/customer dispatch pack
        assert (
            client.post(
                "/api/v1/mfg-intel/action-pack",
                headers=op,
                json={"language_code": "en-IN"},
            ).status_code
            == 403
        )

        # Seed short SKU + production job + open WO in FAC-01
        client.post(
            "/api/v1/ops/inventory/items",
            headers=admin,
            json={
                "sku": "BRG-6205",
                "name": "Spindle Bearing 6205",
                "category": "SPARE_PART",
                "supplier_name": "Apex Bearings",
                "on_hand_qty": 1,
                "reorder_point": 5,
                "unit_cost_inr": 850,
                "avg_daily_usage": 0.5,
                "lead_time_days": 10,
            },
        )
        client.post(
            "/api/v1/ops/jobs",
            headers=admin,
            json={
                "job_code": "PO-901",
                "product_name": "Shaft Flange",
                "machine_id": "mch-cnc-04",
                "target_qty": 250,
                "due_date": "2026-12-30",
                "required_skus": ["BRG-6205"],
            },
        )
        client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "ap-wo-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "Spindle bearing grinding noise",
                "reported_symptoms": ["grinding"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        )

        # English pack cites live SKU, job code, and open work order
        en_res = client.post(
            "/api/v1/mfg-intel/action-pack",
            headers=admin,
            json={"language_code": "en-IN", "include_audio": False},
        )
        assert en_res.status_code == 200
        en_body = en_res.json()
        by_kind = {m["kind"]: m for m in en_body["messages"]}
        assert "BRG-6205" in by_kind["vendor_rfq"]["body_text"]
        assert "PO-901" in by_kind["customer_delay_notice"]["body_text"]
        assert "CNC-04" in by_kind["shift_handover"]["body_text"]
        assert "never auto-sends" in en_body["safety_notice"]

        # Hindi pack uses Mayura translation + Bulbul audio
        hi_res = client.post(
            "/api/v1/mfg-intel/action-pack",
            headers=admin,
            json={"language_code": "hi-IN", "include_audio": True},
        )
        assert hi_res.status_code == 200
        hi_body = hi_res.json()
        assert hi_body["audio_base64"] == "BB=="
        assert all("HI-DRAFT" in m["body_text"] for m in hi_body["messages"])

        # FAC-02 cannot see FAC-01 SKUs or jobs in its Action Pack
        f2_res = client.post(
            "/api/v1/mfg-intel/action-pack",
            headers=admin2,
            json={"language_code": "en-IN"},
        )
        f2_by_kind = {m["kind"]: m for m in f2_res.json()["messages"]}
        assert f2_by_kind["vendor_rfq"]["source_refs"] == []
        assert f2_by_kind["customer_delay_notice"]["source_refs"] == []
    finally:
        app.dependency_overrides.clear()
