"""Authentication and demo user directory endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.core.rate_limit import limit_auth_requests
from app.core.security import create_access_token, verify_password
from app.repositories.in_memory import InMemoryFactoryStore, UserRecord, get_store
from app.schemas.domain import LoginRequest, LoginResponse, UserPublic

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(limit_auth_requests)])
def login(
    payload: LoginRequest,
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> LoginResponse:
    user = store.get_user_by_email(payload.email)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token, expires = create_access_token(
        user_id=user.id,
        factory_id=user.factory_id,
        role=user.role.value,
    )
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="USER_LOGIN",
        entity_type="user",
        entity_id=user.id,
    )
    return LoginResponse(
        access_token=token,
        expires_in_seconds=expires,
        user=user.to_public(),
    )


@router.get("/me", response_model=UserPublic)
def me(user: Annotated[UserRecord, Depends(get_current_user)]) -> UserPublic:
    return user.to_public()


@router.get("/demo-users", response_model=list[UserPublic])
def list_demo_users(
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> list[UserPublic]:
    """Return seeded role accounts (no passwords or tokens) for the dev/demo UI."""
    return [u.to_public() for u in store.users.values() if u.is_active]
