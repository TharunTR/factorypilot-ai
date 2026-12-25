"""Saaras v4 Speech-to-Text adapter (POST /speech-to-text)."""

import json
from pathlib import Path

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamResponseError, SarvamValidationError
from app.schemas.ai import TranscriptionResponse

ALLOWED_AUDIO_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".aac",
    ".flac",
    ".ogg",
    ".opus",
    ".m4a",
    ".mp4",
    ".aiff",
    ".amr",
    ".wma",
    ".webm",
}
ALLOWED_MODES = {"transcribe", "translate", "verbatim", "translit", "codemix"}
MAX_KEYTERMS = 50


class SaarasSTTService:
    """Adapter for Sarvam Saaras v4 REST speech-to-text (<=30s clips)."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    async def transcribe(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str | None = None,
        mode: str = "codemix",
        keyterms: list[str] | None = None,
    ) -> TranscriptionResponse:
        if not file_bytes:
            raise SarvamValidationError("Uploaded audio file is empty.", status_code=400)

        max_bytes = self._client.settings.max_audio_upload_mb * 1024 * 1024
        if len(file_bytes) > max_bytes:
            raise SarvamValidationError(
                f"Audio file exceeds {self._client.settings.max_audio_upload_mb} MB limit.",
                status_code=413,
            )

        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            supported = ", ".join(sorted(ALLOWED_AUDIO_EXTENSIONS))
            raise SarvamValidationError(
                f"Unsupported audio format '{ext or 'unknown'}'. Supported: {supported}",
                status_code=400,
            )

        if mode not in ALLOWED_MODES:
            raise SarvamValidationError(
                f"Unsupported transcription mode '{mode}'.",
                status_code=400,
            )

        model = self._client.settings.sarvam_stt_model
        multipart_fields: list[
            tuple[str, tuple[str | None, bytes | str] | tuple[str, bytes, str]]
        ] = [
            ("file", (filename, file_bytes, content_type or "application/octet-stream")),
            ("model", (None, model)),
            ("mode", (None, mode)),
        ]
        if language_code and language_code.strip():
            multipart_fields.append(("language_code", (None, language_code.strip())))
        if keyterms:
            cleaned_terms = [term.strip() for term in keyterms[:MAX_KEYTERMS] if term.strip()]
            if cleaned_terms:
                multipart_fields.append(("keyterms", (None, json.dumps(cleaned_terms))))

        payload, latency_ms = await self._client.request_json(
            "POST",
            "/speech-to-text",
            files=multipart_fields,
        )

        transcript = payload.get("transcript")
        if not isinstance(transcript, str):
            raise SarvamResponseError(
                "Sarvam Saaras response missing 'transcript' string.",
                status_code=502,
                error_code="missing_transcript",
                request_id=payload.get("request_id"),
            )

        lang_prob = payload.get("language_probability")
        return TranscriptionResponse(
            transcript=transcript,
            language_code=payload.get("language_code"),
            language_probability=float(lang_prob) if isinstance(lang_prob, (int, float)) else None,
            mode=mode,
            model=model,
            request_id=payload.get("request_id"),
            latency_ms=latency_ms,
        )
