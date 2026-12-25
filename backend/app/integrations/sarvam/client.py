"""Resilient HTTP client for Sarvam AI REST endpoints with safe bounded retries."""

import asyncio
import logging
import time
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.integrations.sarvam.errors import (
    SarvamAuthError,
    SarvamError,
    SarvamNotConfiguredError,
    SarvamQuotaError,
    SarvamRateLimitError,
    SarvamTimeoutError,
    SarvamValidationError,
)

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS_CODES = {429, 502, 503, 504}


def _parse_error_payload(response: httpx.Response) -> tuple[str, str | None, str | None]:
    """Parse standard Sarvam error shape without leaking credentials."""
    try:
        data = response.json()
    except ValueError:
        return f"Sarvam API returned HTTP {response.status_code}", None, None

    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            message = str(err.get("message") or f"HTTP {response.status_code}")
            code = str(err["code"]) if err.get("code") is not None else None
            req_id = str(err["request_id"]) if err.get("request_id") is not None else None
            return message, code, req_id
        if data.get("message"):
            return str(data["message"]), None, None

    return f"Sarvam API returned HTTP {response.status_code}", None, None


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        seconds = float(header_value.strip())
    except ValueError:
        return None
    return max(0.0, min(seconds, 10.0))


def _error_for_status(response: httpx.Response) -> SarvamError:
    message, code, request_id = _parse_error_payload(response)
    status = response.status_code
    if status == 403 or status == 401 or code == "invalid_api_key_error":
        return SarvamAuthError(
            message, status_code=status, error_code=code, request_id=request_id, retryable=False
        )
    if status == 402 or code == "insufficient_quota_error":
        return SarvamQuotaError(
            message, status_code=status, error_code=code, request_id=request_id, retryable=False
        )
    if status in (429, 503) and code in (
        "rate_limit_exceeded_error",
        "model_rate_limit_exceeded_error",
        "seat_budget_exhausted_error",
        None,
    ):
        return SarvamRateLimitError(
            message, status_code=status, error_code=code, request_id=request_id, retryable=True
        )
    if status in (400, 413, 422):
        return SarvamValidationError(
            message, status_code=status, error_code=code, request_id=request_id, retryable=False
        )
    return SarvamError(
        message,
        status_code=status,
        error_code=code,
        request_id=request_id,
        retryable=status in _RETRYABLE_STATUS_CODES,
    )


class SarvamHTTPClient:
    """Shared async HTTP wrapper for verified Sarvam AI REST endpoints."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport

    @property
    def base_url(self) -> str:
        return self.settings.sarvam_base_url.rstrip("/")

    def _require_api_key(self) -> str:
        key = self.settings.sarvam_api_key.strip()
        if not key:
            raise SarvamNotConfiguredError()
        return key

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        files: Any | None = None,
        data: dict[str, Any] | None = None,
        use_bearer_auth: bool = False,
    ) -> tuple[dict[str, Any], float]:
        """Execute an HTTP request against Sarvam AI with bounded retries."""
        api_key = self._require_api_key()
        url = f"{self.base_url}/{path.lstrip('/')}"
        headers: dict[str, str] = {"api-subscription-key": api_key}
        if use_bearer_auth:
            headers["Authorization"] = f"Bearer {api_key}"

        max_attempts = max(1, self.settings.sarvam_max_retries + 1)
        timeout = httpx.Timeout(self.settings.sarvam_request_timeout_seconds)
        started = time.perf_counter()

        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            for attempt in range(1, max_attempts + 1):
                try:
                    response = await client.request(
                        method,
                        url,
                        headers=headers,
                        json=json_body,
                        files=files,
                        data=data,
                    )
                except httpx.TimeoutException as exc:
                    if attempt < max_attempts:
                        backoff = min(0.5 * (2 ** (attempt - 1)), 4.0)
                        logger.warning(
                            "Sarvam request timeout on %s (attempt %s/%s); retrying in %.1fs",
                            path,
                            attempt,
                            max_attempts,
                            backoff,
                        )
                        await asyncio.sleep(backoff)
                        continue
                    raise SarvamTimeoutError(
                        "Sarvam API request timed out.",
                        status_code=504,
                        error_code="sarvam_timeout",
                        retryable=True,
                    ) from exc
                except httpx.HTTPError as exc:
                    if attempt < max_attempts:
                        backoff = min(0.5 * (2 ** (attempt - 1)), 4.0)
                        await asyncio.sleep(backoff)
                        continue
                    raise SarvamError(
                        "Unable to reach Sarvam API.",
                        status_code=502,
                        error_code="sarvam_connection_error",
                        retryable=True,
                    ) from exc

                if response.status_code < 400:
                    latency_ms = round((time.perf_counter() - started) * 1000, 2)
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise SarvamError(
                            "Sarvam API returned invalid JSON.",
                            status_code=502,
                            error_code="invalid_json_response",
                        ) from exc
                    if not isinstance(payload, dict):
                        raise SarvamError(
                            "Sarvam API returned unexpected response shape.",
                            status_code=502,
                            error_code="unexpected_response_shape",
                        )
                    return payload, latency_ms

                error = _error_for_status(response)
                if error.retryable and attempt < max_attempts:
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    backoff = retry_after if retry_after is not None else min(
                        0.5 * (2 ** (attempt - 1)), 4.0
                    )
                    logger.warning(
                        "Sarvam transient error %s (%s) on %s (attempt %s/%s); retrying in %.1fs",
                        error.status_code,
                        error.error_code,
                        path,
                        attempt,
                        max_attempts,
                        backoff,
                    )
                    await asyncio.sleep(backoff)
                    continue
                raise error

        raise SarvamError("Sarvam API request exhausted retries.", status_code=502)
