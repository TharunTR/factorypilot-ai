"""Mayura v1 operational translation adapter (POST /translate)."""

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamResponseError
from app.schemas.intelligence import TranslateRequest, TranslateResponse


class MayuraTranslateService:
    """Adapter for Sarvam Mayura v1 (<=1,000 chars, supports code-mixed register)."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    async def translate(self, request: TranslateRequest) -> TranslateResponse:
        model = self._client.settings.sarvam_translate_model
        payload, latency_ms = await self._client.request_json(
            "POST",
            "/translate",
            json_body={
                "input": request.text,
                "source_language_code": request.source_language_code,
                "target_language_code": request.target_language_code,
                "model": model,
                "mode": request.mode,
            },
        )
        translated = payload.get("translated_text")
        if not isinstance(translated, str):
            raise SarvamResponseError(
                "Mayura response missing 'translated_text'.",
                status_code=502,
                error_code="missing_translated_text",
                request_id=payload.get("request_id"),
            )
        return TranslateResponse(
            translated_text=translated,
            source_language_code=payload.get("source_language_code"),
            target_language_code=request.target_language_code,
            mode=request.mode,
            model=model,
            request_id=payload.get("request_id"),
            latency_ms=latency_ms,
        )
