"""Shared pytest fixtures."""

import pytest

from app.core.rate_limit import ai_rate_limiter, auth_rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiters() -> None:
    ai_rate_limiter.reset()
    auth_rate_limiter.reset()
