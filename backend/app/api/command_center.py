"""Consolidated Management Command Center endpoint."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.api.deps import require_roles
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store
from app.schemas.domain import UserRole
from app.services.command_center import build_command_center

router = APIRouter(prefix="/command-center", tags=["command-center"])


@router.get("")
def get_command_center(
    user: Annotated[
        UserRecord, Depends(require_roles(UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN))
    ],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> dict[str, Any]:
    """Return end-to-end connected causal chains across all 4 manufacturing domains."""
    return build_command_center(store, user.factory_id)
