"""Tests for Sarvam Vision, EmbeddingGemma 2, Mayura v1, and Sarvam Prism."""

import json

import httpx
from fastapi.testclient import TestClient

from app.api.intelligence import (
    get_embedding_service,
    get_prism_service,
    get_translate_service,
    get_vision_service,
)
from app.core.config import Settings
from app.integrations.sarvam import (
    EmbeddingGemmaService,
    MayuraTranslateService,
    SarvamHTTPClient,
    SarvamPrismService,
    SarvamVisionService,
)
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


def test_vision_manual_upload_poll_and_semantic_search_indexing() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    emb_calls = 0

    def vision_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/doc-ai/v1/job/parse":
            return httpx.Response(200, json={"job_id": "job-vis-1", "status": "pending"})
        if request.url.path == "/doc-ai/v1/job/job-vis-1/status":
            return httpx.Response(200, json={"job_id": "job-vis-1", "status": "completed"})
        if request.url.path == "/doc-ai/v1/job/job-vis-1/results":
            return httpx.Response(
                200,
                json={
                    "markdown": (
                        "Spindle bearing lubrication every 200 hours.\n\nCheck coolant filter."
                    ),
                    "annotations": {"pages": 2},
                },
            )
        return httpx.Response(404)

    def emb_handler(request: httpx.Request) -> httpx.Response:
        nonlocal emb_calls
        emb_calls += 1
        body = json.loads(request.content.decode("utf-8"))
        data = []
        for idx, text in enumerate(body["input"]):
            # Simple deterministic 2D unit-like vectors emphasizing spindle/bearing vs coolant
            t = text.lower()
            if "spindle" in t or "bearing" in t or "vibration" in t:
                vec = [0.95, 0.05]
            else:
                vec = [0.05, 0.95]
            data.append({"index": idx, "embedding": vec})
        return httpx.Response(200, json={"data": data})

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_vision_service] = lambda: SarvamVisionService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(vision_handler))
    )
    app.dependency_overrides[get_embedding_service] = lambda: EmbeddingGemmaService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(emb_handler))
    )
    try:
        client = TestClient(app)
        op_hdr = _login(client, "operator@demo.factory")
        admin_hdr = _login(client, "admin@demo.factory")

        # Operator forbidden from uploading machine manuals
        assert (
            client.post(
                "/api/v1/intel/manuals/upload",
                headers=op_hdr,
                files={"file": ("manual.pdf", b"%PDF-1.4", "application/pdf")},
            ).status_code
            == 403
        )

        up = client.post(
            "/api/v1/intel/manuals/upload",
            headers=admin_hdr,
            files={"file": ("cnc04.pdf", b"%PDF-1.4", "application/pdf")},
            data={"mode": "parse", "machine_id": "mch-cnc-04"},
        )
        assert up.status_code == 201
        doc_id = up.json()["id"]
        assert up.json()["status"] == "pending"

        ref = client.get(f"/api/v1/intel/manuals/{doc_id}/refresh", headers=admin_hdr)
        assert ref.status_code == 200
        assert ref.json()["status"] == "completed"
        assert ref.json()["chunk_count"] == 2

        # Add a work order so search mixes manuals + work orders
        client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-sem-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "Spindle vibration noise noticed",
                "reported_symptoms": ["vibration"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        )

        s1 = client.post(
            "/api/v1/intel/search",
            headers=admin_hdr,
            json={"query": "bearing vibration", "top_k": 3},
        )
        assert s1.status_code == 200
        hits = s1.json()["hits"]
        assert len(hits) == 3
        assert hits[0]["score"] >= hits[-1]["score"]
        assert emb_calls == 2  # 1 batch docs + 1 query

        # Second identical search hits vector cache (0 extra embedding calls!)
        s2 = client.post(
            "/api/v1/intel/search",
            headers=admin_hdr,
            json={"query": "bearing vibration", "top_k": 3},
        )
        assert s2.status_code == 200
        assert emb_calls == 2

        # exclude_work_order_id hides the current ticket from its own similar-issues lookup
        wo_id = next(iter(store.work_orders.keys()))
        s3 = client.post(
            "/api/v1/intel/search",
            headers=admin_hdr,
            json={"query": "bearing vibration", "exclude_work_order_id": wo_id, "top_k": 5},
        )
        assert s3.status_code == 200
        assert all(h["source_id"] != wo_id for h in s3.json()["hits"])
    finally:
        app.dependency_overrides.clear()


def test_mayura_translation_and_prism_classification_with_cache_and_safety() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")
    calls = {"mayura": 0, "prism": 0}

    def tr_handler(_req: httpx.Request) -> httpx.Response:
        calls["mayura"] += 1
        return httpx.Response(
            200,
            json={
                "request_id": "tr-1",
                "translated_text": "CNC-04 coolant pump जांचें।",
                "source_language_code": "en-IN",
            },
        )

    def prism_handler(_req: httpx.Request) -> httpx.Response:
        calls["prism"] += 1
        return httpx.Response(
            200,
            json={
                "model": "sarvam-prism",
                "answers": {
                    "incident_type": {
                        "choice": "mechanical",
                        "confidence": 0.91,
                        "probabilities": {"mechanical": 0.92, "electrical": 0.08},
                    },
                    "review_queue": {
                        "choice": "mechanical_team",
                        "confidence": 0.89,
                        "probabilities": {"mechanical_team": 0.9, "electrical_team": 0.1},
                    },
                },
            },
        )

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_translate_service] = lambda: MayuraTranslateService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(tr_handler))
    )
    app.dependency_overrides[get_prism_service] = lambda: SarvamPrismService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(prism_handler))
    )
    try:
        client = TestClient(app)
        sup_hdr = _login(client, "supervisor@demo.factory")

        for expected_hit in (False, True):
            r = client.post(
                "/api/v1/intel/translate",
                headers=sup_hdr,
                json={
                    "text": "Check CNC-04 coolant pump.",
                    "target_language_code": "hi-IN",
                    "mode": "modern-colloquial",
                },
            )
            assert r.status_code == 200
            assert r.json()["cache_hit"] is expected_hit
            assert "coolant" in r.json()["translated_text"]

        for expected_hit in (False, True):
            p = client.post(
                "/api/v1/intel/classify",
                headers=sup_hdr,
                json={"text": "CNC-04 spindle vibrating"},
            )
            assert p.status_code == 200
            body = p.json()
            assert body["cache_hit"] is expected_hit
            assert body["incident_type"]["choice"] == "mechanical"
            assert body["review_queue"]["choice"] == "mechanical_team"
            assert "NOT determine machine safety" in body["safety_notice"]

        assert calls == {"mayura": 1, "prism": 1}
    finally:
        app.dependency_overrides.clear()


def test_semantic_search_falls_back_to_keyword_when_embeddings_fail() -> None:
    store = InMemoryFactoryStore(demo_password="factorypilot-demo")

    def fail_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"message": "down", "code": "down"}})

    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_embedding_service] = lambda: EmbeddingGemmaService(
        SarvamHTTPClient(settings=_mock_settings(), transport=httpx.MockTransport(fail_handler))
    )
    try:
        client = TestClient(app)
        op_hdr = _login(client, "operator@demo.factory")
        sup_hdr = _login(client, "supervisor@demo.factory")

        client.post(
            "/api/v1/work-orders",
            headers=op_hdr,
            json={
                "idempotency_key": "idem-kw-1",
                "machine_id": "mch-cnc-04",
                "original_report_text": "Spindle overheating badly",
                "reported_symptoms": ["overheating"],
                "reported_operating_status": "STOPPED",
                "run_ai_extraction": False,
            },
        )
        res = client.post(
            "/api/v1/intel/search",
            headers=sup_hdr,
            json={"query": "spindle overheating"},
        )
        assert res.status_code == 200
        assert res.json()["fallback_used"] is True
        assert res.json()["hits"][0]["score"] == 1.0
    finally:
        app.dependency_overrides.clear()


def test_vision_extract_handles_singular_result_key() -> None:
    from app.api.intelligence import _extract_result_text_and_data

    text, data, annotations = _extract_result_text_and_data(
        {
            "job_id": "job-1",
            "status": "completed",
            "result": {"document_title": "CNC-04 Card", "machine_identifier": "CNC-04"},
            "annotations": {"pages": 1},
        }
    )
    assert data == {"document_title": "CNC-04 Card", "machine_identifier": "CNC-04"}
    assert text is not None and "CNC-04 Card" in text
    assert annotations == {"pages": 1}
