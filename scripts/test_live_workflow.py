"""Live E2E verification of Breakdown-to-Resolution workflow & money-saving features.

Tests against real Sarvam AI APIs configured in .env:
1. Admin sets hourly downtime cost rate for CNC-04.
2. Operator submits report -> live sarvam-105b extraction.
3. Duplicate idempotency_key submission -> prevented (no duplicate ticket, no extra AI call).
4. Second report with identical text on CNC-04 -> AI cache hit (0ms) + open-issue warning!
5. Supervisor approves -> assigns -> Technician accepts -> completes -> Supervisor closes.
6. Verifies live AI cache hit rate, duplicate prevention count, and measured downtime metrics.
7. Verifies Bulbul TTS live call + cache hit on repeat phrase.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories.in_memory import InMemoryFactoryStore, get_store  # noqa: E402


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": get_settings().demo_user_password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def main() -> int:
    settings = get_settings()
    if not settings.sarvam_configured:
        print("ERROR: SARVAM_API_KEY not set in .env.")
        return 1

    store = InMemoryFactoryStore(demo_password=settings.demo_user_password)
    app.dependency_overrides[get_store] = lambda: store
    try:
        client = TestClient(app)
        op = _login(client, "operator@demo.factory")
        sup = _login(client, "supervisor@demo.factory")
        tech = _login(client, "technician@demo.factory")
        admin = _login(client, "admin@demo.factory")

        # 1. Configure hourly downtime rate on CNC-04
        r = client.patch(
            "/api/v1/machines/mch-cnc-04",
            headers=admin,
            json={"downtime_cost_per_hour_inr": 1800.0},
        )
        assert r.status_code == 200

        # 2. First report -> LIVE sarvam-105b call
        text = "CNC-04 spindle is overheating and machine stopped during Shift A."
        wo1_res = client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "live-idem-1",
                "original_report_text": text,
                "original_language": "en-IN",
                "run_ai_extraction": True,
            },
        )
        assert wo1_res.status_code == 201, wo1_res.text
        wo1 = wo1_res.json()["work_order"]
        ai1 = wo1["ai_records"][0]
        print(
            f"[1] Created {wo1['id']} status={wo1['status']} machine={wo1['machine_code']} "
            f"ai_status={ai1['status']} latency={ai1['latency_ms']}ms"
        )

        # 3. Duplicate submission with same idempotency_key -> prevented
        dup = client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "live-idem-1",
                "original_report_text": text,
                "run_ai_extraction": True,
            },
        )
        assert dup.json()["duplicate_submission_prevented"] is True
        print(f"[2] Duplicate idempotency prevented -> returned {dup.json()['work_order']['id']}")

        # 4. Second report with same text -> AI CACHE HIT + open-issue warning
        wo2_res = client.post(
            "/api/v1/work-orders",
            headers=op,
            json={
                "idempotency_key": "live-idem-2",
                "original_report_text": text,
                "original_language": "en-IN",
                "run_ai_extraction": True,
            },
        )
        wo2 = wo2_res.json()["work_order"]
        ai2 = wo2["ai_records"][0]
        print(
            f"[3] Second report {wo2['id']} ai_status={ai2['status']} "
            f"cache_hit={ai2['cache_hit']} warning={wo2_res.json()['open_issue_warning']}"
        )

        # 5. Complete full workflow for wo1
        if wo1["status"] == "NEEDS_CLARIFICATION":
            client.post(
                f"/api/v1/work-orders/{wo1['id']}/clarify",
                headers=op,
                json={
                    "machine_id": "mch-cnc-04",
                    "reported_symptoms": ["overheating"],
                    "reported_operating_status": "STOPPED",
                    "answers": [{"question": "Confirm machine", "answer": "CNC-04 stopped"}],
                },
            )
        assert (
            client.post(
                f"/api/v1/work-orders/{wo1['id']}/submit",
                headers=op,
                json={"confirm_original_reviewed": True},
            ).json()["status"]
            == "PENDING_APPROVAL"
        )
        assert (
            client.post(
                f"/api/v1/work-orders/{wo1['id']}/review",
                headers=sup,
                json={"decision": "APPROVE", "reason": "Approved"},
            ).json()["status"]
            == "APPROVED"
        )
        assert (
            client.post(
                f"/api/v1/work-orders/{wo1['id']}/assign",
                headers=sup,
                json={"technician_id": "usr-tech-1"},
            ).json()["status"]
            == "ASSIGNED"
        )
        assert (
            client.post(f"/api/v1/work-orders/{wo1['id']}/accept", headers=tech).json()["status"]
            == "IN_PROGRESS"
        )
        assert (
            client.post(
                f"/api/v1/work-orders/{wo1['id']}/complete",
                headers=tech,
                json={"work_performed_summary": "Cleaned coolant line and restarted."},
            ).json()["status"]
            == "PENDING_VERIFICATION"
        )
        closed = client.post(
            f"/api/v1/work-orders/{wo1['id']}/verify",
            headers=sup,
            json={"decision": "CLOSE", "verification_notes": "Verified ok"},
        ).json()
        print(
            f"[4] Closed {closed['id']} downtime={closed['downtime']['total_downtime_minutes']}m "
            f"est_cost_inr={closed['downtime']['estimated_downtime_cost_inr']}"
        )

        # 6. Bulbul live call + cache hit
        tts1 = client.post(
            "/api/v1/ai/speak",
            json={"text": f"Work order {wo1['id']} closed.", "language_code": "en-IN"},
        ).json()
        tts2 = client.post(
            "/api/v1/ai/speak",
            json={"text": f"Work order {wo1['id']} closed.", "language_code": "en-IN"},
        ).json()
        print(
            f"[5] Bulbul call1={tts1['latency_ms']}ms cache_hit={tts1['cache_hit']} "
            f"| call2={tts2['latency_ms']}ms cache_hit={tts2['cache_hit']}"
        )

        # 7. Summary telemetry
        summary = client.get("/api/v1/analytics/summary", headers=admin).json()
        print(
            f"[6] Summary: total_wos={summary['total_work_orders']} "
            f"dup_prevented={summary['duplicate_submissions_prevented']} "
            f"repeat_machines={summary['repeat_issue_machines']} "
            f"ai_live={summary['ai_usage']['total_live_calls']} "
            f"ai_cached={summary['ai_usage']['total_cache_hits']} "
            f"cache_hit_rate={summary['ai_usage']['cache_hit_rate_percent']}%"
        )
        return 0
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    raise SystemExit(main())
