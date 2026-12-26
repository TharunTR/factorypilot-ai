"""Sarvam Vision / Document AI adapter (/doc-ai/v1/job/{parse,extract,status,results})."""

import json
from pathlib import Path
from typing import Any, Literal

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamResponseError, SarvamValidationError

ALLOWED_DOC_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tiff", ".tif"}
MAX_DOC_SIZE_BYTES = 20 * 1024 * 1024

MANUAL_EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "document_title": {"type": "string"},
        "machine_identifier": {"type": "string"},
        "maintenance_schedules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "task": {"type": "string"},
                    "interval": {"type": "string"},
                    "notes": {"type": "string"},
                },
            },
        },
        "inspection_checklists": {"type": "array", "items": {"type": "string"}},
        "spare_parts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "part_name": {"type": "string"},
                    "part_number": {"type": "string"},
                    "specification": {"type": "string"},
                },
            },
        },
    },
}


class SarvamVisionService:
    """Async job client for Sarvam Vision Document AI (parse & extract)."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    def _validate_file(self, file_bytes: bytes, filename: str) -> str:
        if not file_bytes:
            raise SarvamValidationError("Uploaded document file is empty.", status_code=400)
        if len(file_bytes) > MAX_DOC_SIZE_BYTES:
            raise SarvamValidationError("Document exceeds 20 MB limit.", status_code=413)
        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_DOC_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_DOC_EXTENSIONS))
            raise SarvamValidationError(
                f"Unsupported document format '{ext or 'unknown'}'. Allowed: {allowed}",
                status_code=400,
            )
        return ext

    async def start_job(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        mode: Literal["parse", "extract"] = "extract",
    ) -> tuple[str, str, float]:
        """Submit a parse or extract job; returns (job_id, status, latency_ms)."""
        self._validate_file(file_bytes, filename)
        multipart: list[tuple[str, tuple[str | None, bytes | str] | tuple[str, bytes, str]]] = [
            ("file", (filename, file_bytes, content_type or "application/octet-stream")),
        ]
        if mode == "extract":
            multipart.append(("schema", (None, json.dumps(MANUAL_EXTRACTION_SCHEMA))))
            multipart.append(("output_format", (None, "json")))
            path = "/doc-ai/v1/job/extract"
        else:
            multipart.append(("output_format", (None, "md")))
            path = "/doc-ai/v1/job/parse"

        payload, latency_ms = await self._client.request_json("POST", path, files=multipart)
        job_id = payload.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            raise SarvamResponseError(
                "Sarvam Document AI response missing 'job_id'.",
                status_code=502,
                error_code="missing_job_id",
            )
        status = str(payload.get("status") or "pending").lower()
        return job_id, status, latency_ms

    async def get_status(self, job_id: str) -> tuple[str, dict[str, Any]]:
        payload, _latency = await self._client.request_json(
            "GET", f"/doc-ai/v1/job/{job_id}/status"
        )
        status = str(payload.get("status") or payload.get("job_state") or "pending").lower()
        return status, payload

    async def get_results(self, job_id: str) -> dict[str, Any]:
        payload, _latency = await self._client.request_json(
            "GET", f"/doc-ai/v1/job/{job_id}/results"
        )
        return payload
