"""Abstract AI provider interfaces so business logic stays decoupled from one vendor."""

from typing import Protocol

from app.schemas.ai import (
    BreakdownExtractionResult,
    SpeakRequest,
    SpeakResponse,
    TranscriptionResponse,
)


class STTProvider(Protocol):
    async def transcribe(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str | None = None,
        mode: str = "codemix",
        keyterms: list[str] | None = None,
    ) -> TranscriptionResponse: ...


class LLMExtractionProvider(Protocol):
    async def extract_breakdown(
        self,
        *,
        report_text: str,
        known_machines: list[str] | None = None,
        language_hint: str | None = None,
    ) -> tuple[BreakdownExtractionResult, str | None, float]: ...


class TTSProvider(Protocol):
    async def synthesize(self, request: SpeakRequest) -> SpeakResponse: ...
