"""Health, readiness, and service status schemas."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    status: str
    storage_mode: str
    database: str
    sarvam_configured: bool


class SystemStatusResponse(BaseModel):
    service: str
    version: str
    phase: str
    storage_mode: str
    sarvam_configured: bool
    models: dict[str, str]
