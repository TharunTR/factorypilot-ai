"""Bulbul v4-flash Text-to-Speech adapter (POST /text-to-speech) with text fallback."""

import logging

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamError, SarvamValidationError
from app.schemas.ai import SpeakRequest, SpeakResponse

logger = logging.getLogger(__name__)

_OPUS_ALLOWED_SAMPLE_RATES = {8000, 16000, 24000, 48000}


class BulbulTTSService:
    """Adapter for Sarvam Bulbul v4-flash text-to-speech."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    async def synthesize(self, request: SpeakRequest) -> SpeakResponse:
        if (
            request.output_audio_codec == "opus"
            and request.speech_sample_rate not in _OPUS_ALLOWED_SAMPLE_RATES
        ):
            raise SarvamValidationError(
                "Opus codec supports only 8000, 16000, 24000, or 48000 Hz sample rates.",
                status_code=422,
                error_code="invalid_opus_sample_rate",
            )

        model = self._client.settings.sarvam_tts_model
        body: dict[str, object] = {
            "text": request.text,
            "language_code": request.language_code,
            "model": model,
            "output_audio_codec": request.output_audio_codec,
            "speech_sample_rate": request.speech_sample_rate,
            "pace": request.pace,
        }
        if request.speaker:
            body["speaker"] = request.speaker

        try:
            payload, latency_ms = await self._client.request_json(
                "POST",
                "/text-to-speech",
                json_body=body,
            )
        except SarvamError as exc:
            logger.warning(
                "Bulbul TTS failed (%s); returning accessible text fallback.",
                exc.error_code or exc.status_code,
            )
            return SpeakResponse(
                text=request.text,
                language_code=request.language_code,
                model=model,
                speaker=request.speaker,
                output_audio_codec=request.output_audio_codec,
                audio_base64=None,
                request_id=exc.request_id,
                latency_ms=0.0,
                fallback_used=True,
                fallback_reason=exc.message,
            )

        audios = payload.get("audios")
        audio_b64 = (
            audios[0]
            if isinstance(audios, list) and audios and isinstance(audios[0], str)
            else None
        )
        if audio_b64 is None:
            return SpeakResponse(
                text=request.text,
                language_code=request.language_code,
                model=model,
                speaker=request.speaker,
                output_audio_codec=request.output_audio_codec,
                audio_base64=None,
                request_id=payload.get("request_id"),
                latency_ms=latency_ms,
                fallback_used=True,
                fallback_reason="Sarvam Bulbul response did not include audio data.",
            )

        return SpeakResponse(
            text=request.text,
            language_code=request.language_code,
            model=model,
            speaker=request.speaker,
            output_audio_codec=request.output_audio_codec,
            audio_base64=audio_b64,
            request_id=payload.get("request_id"),
            latency_ms=latency_ms,
            fallback_used=False,
        )
