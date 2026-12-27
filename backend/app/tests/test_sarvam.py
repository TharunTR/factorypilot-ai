"""Unit and API tests for Sarvam AI adapters (Saaras v4, Sarvam 105B, Bulbul v4-flash)."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.ai import get_llm_service, get_stt_service, get_tts_service
from app.core.config import Settings
from app.integrations.sarvam import (
    BulbulTTSService,
    SaarasSTTService,
    SarvamHTTPClient,
    SarvamLLMService,
)
from app.integrations.sarvam.errors import (
    SarvamAuthError,
    SarvamNotConfiguredError,
    SarvamQuotaError,
    SarvamResponseError,
    SarvamValidationError,
)
from app.main import app
from app.schemas.ai import SpeakRequest


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "sarvam_api_key": "test-fake-key-do-not-use",
        "sarvam_base_url": "https://api.sarvam.ai",
        "sarvam_max_retries": 2,
        "sarvam_request_timeout_seconds": 5.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _make_client(
    handler, *, settings: Settings | None = None
) -> SarvamHTTPClient:
    return SarvamHTTPClient(
        settings=settings or _make_settings(),
        transport=httpx.MockTransport(handler),
    )


def test_ai_health_never_exposes_api_key() -> None:
    client = TestClient(app)
    res = client.get("/api/v1/ai/health")
    assert res.status_code == 200
    body = res.json()
    assert body["models"] == {
        "stt": "saaras:v4",
        "llm": "sarvam-105b",
        "tts": "bulbul:v4-flash",
    }
    assert "sarvam_api_key" not in body


@pytest.mark.anyio
async def test_unconfigured_key_raises_not_configured() -> None:
    client = _make_client(
        lambda _req: httpx.Response(200, json={}),
        settings=_make_settings(sarvam_api_key=""),
    )
    with pytest.raises(SarvamNotConfiguredError):
        await client.request_json("POST", "/v2/chat/completions", json_body={})


@pytest.mark.anyio
async def test_saaras_transcribe_success_and_auth_header() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["header"] = request.headers.get("api-subscription-key")
        captured["body"] = request.content.decode("utf-8", errors="ignore")
        return httpx.Response(
            200,
            json={
                "request_id": "req-stt-1",
                "transcript": "CNC-04 spindle noise aa raha hai",
                "language_code": "hi-IN",
                "language_probability": 0.94,
            },
        )

    stt = SaarasSTTService(_make_client(handler))
    res = await stt.transcribe(
        file_bytes=b"RIFFfakewav",
        filename="report.wav",
        content_type="audio/wav",
        mode="codemix",
        keyterms=["CNC-04", "spindle"],
    )
    assert captured["path"] == "/speech-to-text"
    assert captured["header"] == "test-fake-key-do-not-use"
    assert "saaras:v4" in str(captured["body"])
    assert json.dumps(["CNC-04", "spindle"]) in str(captured["body"])
    assert res.transcript == "CNC-04 spindle noise aa raha hai"
    assert res.language_probability == 0.94
    assert res.request_id == "req-stt-1"


@pytest.mark.anyio
async def test_saaras_rejects_bad_format_and_empty_file() -> None:
    stt = SaarasSTTService(_make_client(lambda _req: httpx.Response(200, json={})))
    with pytest.raises(SarvamValidationError) as exc_info:
        await stt.transcribe(
            file_bytes=b"data", filename="notes.txt", content_type="text/plain"
        )
    assert exc_info.value.status_code == 400

    with pytest.raises(SarvamValidationError):
        await stt.transcribe(file_bytes=b"", filename="clip.wav", content_type="audio/wav")


@pytest.mark.anyio
async def test_sarvam_105b_extraction_disables_reasoning_and_validates_schema() -> None:
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/chat/completions"
        assert request.headers.get("Authorization") == "Bearer test-fake-key-do-not-use"
        captured_payload.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "id": "chat-1",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "machine_code_candidate": "CNC-04",
                                    "reported_symptoms": ["grinding noise"],
                                    "reported_operating_status": "STOPPED",
                                    "context_notes": "Shift A",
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

    llm = SarvamLLMService(_make_client(handler))
    result, req_id, latency_ms = await llm.extract_breakdown(
        report_text="CNC-04 grinding noise, stopped in Shift A",
        known_machines=["CNC-04"],
    )
    assert captured_payload["model"] == "sarvam-105b"
    assert captured_payload["reasoning_effort"] is None
    assert captured_payload["response_format"]["type"] == "json_schema"  # type: ignore[index]
    assert result.machine_code_candidate == "CNC-04"
    assert result.reported_operating_status.value == "STOPPED"
    assert req_id == "chat-1"
    assert latency_ms >= 0


@pytest.mark.anyio
async def test_sarvam_105b_handles_empty_content_as_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"id": "chat-empty", "choices": [{"message": {"content": None}}]},
        )

    llm = SarvamLLMService(_make_client(handler))
    with pytest.raises(SarvamResponseError) as exc_info:
        await llm.extract_breakdown(report_text="Machine stopped")
    assert exc_info.value.error_code == "empty_llm_content"


@pytest.mark.anyio
async def test_bulbul_tts_success_and_opus_sample_rate_guard() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/text-to-speech"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "bulbul:v4-flash"
        assert body["language_code"] == "hi-IN"
        return httpx.Response(200, json={"request_id": "tts-1", "audios": ["YWJj"]})

    tts = BulbulTTSService(_make_client(handler))
    res = await tts.synthesize(
        SpeakRequest(text="रिपोर्ट दर्ज हो गई है।", language_code="hi-IN")
    )
    assert not res.fallback_used
    assert res.audio_base64 == "YWJj"
    assert res.request_id == "tts-1"

    with pytest.raises(SarvamValidationError) as exc_info:
        await tts.synthesize(
            SpeakRequest(
                text="Hello",
                language_code="en-IN",
                output_audio_codec="opus",
                speech_sample_rate=22050,
            )
        )
    assert exc_info.value.error_code == "invalid_opus_sample_rate"


@pytest.mark.anyio
async def test_bulbul_falls_back_to_text_on_api_failure() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={"error": {"message": "busy", "code": "rate_limit_exceeded_error"}},
        )

    tts = BulbulTTSService(
        _make_client(handler, settings=_make_settings(sarvam_max_retries=0))
    )
    res = await tts.synthesize(SpeakRequest(text="Confirmed.", language_code="en-IN"))
    assert res.fallback_used is True
    assert res.audio_base64 is None
    assert res.text == "Confirmed."


@pytest.mark.anyio
async def test_client_retries_429_but_not_403_or_402() -> None:
    attempts_429 = 0

    def handler_429(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts_429
        attempts_429 += 1
        if attempts_429 < 2:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"},
                json={"error": {"message": "slow down", "code": "rate_limit_exceeded_error"}},
            )
        return httpx.Response(200, json={"ok": True})

    client_429 = _make_client(handler_429)
    data, _ = await client_429.request_json("POST", "/text-to-speech", json_body={})
    assert data == {"ok": True}
    assert attempts_429 == 2

    attempts_403 = 0

    def handler_403(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts_403
        attempts_403 += 1
        return httpx.Response(
            403, json={"error": {"message": "bad key", "code": "invalid_api_key_error"}}
        )

    with pytest.raises(SarvamAuthError):
        await _make_client(handler_403).request_json("POST", "/text-to-speech", json_body={})
    assert attempts_403 == 1

    attempts_402 = 0

    def handler_402(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts_402
        attempts_402 += 1
        return httpx.Response(
            402, json={"error": {"message": "no credits", "code": "insufficient_quota_error"}}
        )

    with pytest.raises(SarvamQuotaError):
        await _make_client(handler_402).request_json("POST", "/text-to-speech", json_body={})
    assert attempts_402 == 1


def test_api_endpoints_end_to_end_with_mock_overrides() -> None:
    def llm_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "chat-api",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "machine_code_candidate": None,
                                    "reported_symptoms": ["leak"],
                                    "reported_operating_status": "UNKNOWN",
                                    "context_notes": None,
                                    "proposed_priority": "MEDIUM",
                                    "missing_fields": ["machine_code_candidate"],
                                    "clarification_questions": ["Which machine is leaking?"],
                                    "uncertainty_flags": ["Machine ID missing"],
                                }
                            )
                        }
                    }
                ],
            },
        )

    def stt_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "request_id": "stt-api",
                "transcript": "Oil leak ho raha hai",
                "language_code": "hi-IN",
            },
        )

    def tts_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"request_id": "tts-api", "audios": ["AA=="]})

    app.dependency_overrides[get_llm_service] = lambda: SarvamLLMService(_make_client(llm_handler))
    app.dependency_overrides[get_stt_service] = lambda: SaarasSTTService(_make_client(stt_handler))
    app.dependency_overrides[get_tts_service] = lambda: BulbulTTSService(_make_client(tts_handler))
    try:
        client = TestClient(app)

        # Unauthenticated calls to paid AI endpoints must be rejected
        assert client.post("/api/v1/ai/extract", json={"report_text": "leak"}).status_code == 401
        assert client.post("/api/v1/ai/smoke-test").status_code == 401
        assert client.get("/api/v1/ai/usage").status_code == 401

        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "operator@demo.factory", "password": "factorypilot-demo"},
        )
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        # Operator forbidden from running diagnostics smoke-test
        assert client.post("/api/v1/ai/smoke-test", headers=headers).status_code == 403

        extract_res = client.post(
            "/api/v1/ai/extract",
            headers=headers,
            json={"report_text": "There is an oil leak near line B"},
        )
        assert extract_res.status_code == 200
        assert extract_res.json()["requires_clarification"] is True

        stt_res = client.post(
            "/api/v1/ai/transcribe",
            headers=headers,
            files={"file": ("clip.wav", b"RIFFdata", "audio/wav")},
            data={"mode": "codemix"},
        )
        assert stt_res.status_code == 200
        assert stt_res.json()["transcript"] == "Oil leak ho raha hai"

        tts_res = client.post(
            "/api/v1/ai/speak",
            headers=headers,
            json={"text": "Okay", "language_code": "en-IN"},
        )
        assert tts_res.status_code == 200
        assert tts_res.json()["audio_base64"] == "AA=="
    finally:
        app.dependency_overrides.clear()
