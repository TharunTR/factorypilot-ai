"""Typed exceptions for Sarvam AI API integration."""


class SarvamError(Exception):
    """Base error for Sarvam AI operations."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        request_id: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.request_id = request_id
        self.retryable = retryable


class SarvamNotConfiguredError(SarvamError):
    def __init__(self) -> None:
        super().__init__(
            "SARVAM_API_KEY is not configured. Set it in .env to enable Sarvam AI.",
            status_code=503,
            error_code="sarvam_not_configured",
            retryable=False,
        )


class SarvamAuthError(SarvamError):
    pass


class SarvamQuotaError(SarvamError):
    pass


class SarvamRateLimitError(SarvamError):
    pass


class SarvamValidationError(SarvamError):
    pass


class SarvamTimeoutError(SarvamError):
    pass


class SarvamResponseError(SarvamError):
    pass
