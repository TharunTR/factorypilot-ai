"""Machine register and technician listing endpoints (factory-isolated)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user, require_roles
from app.repositories.in_memory import (
    InMemoryFactoryStore,
    MachineRecord,
    UserRecord,
    get_store,
    utc_now,
)
from app.schemas.domain import (
    MachineCreate,
    MachinePublic,
    MachineUpdate,
    UserPublic,
    UserRole,
)

router = APIRouter(prefix="/machines", tags=["machines"])


@router.get("", response_model=list[MachinePublic])
def list_machines(
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> list[MachinePublic]:
    return [
        store.to_machine_public(m)
        for m in store.machines.values()
        if m.factory_id == user.factory_id
    ]


@router.get("/technicians", response_model=list[UserPublic])
def list_factory_technicians(
    user: Annotated[UserRecord, Depends(get_current_user)],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> list[UserPublic]:
    return store.list_technicians(user.factory_id)


@router.post("", response_model=MachinePublic, status_code=status.HTTP_201_CREATED)
def create_machine(
    payload: MachineCreate,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.FACTORY_ADMIN))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> MachinePublic:
    if store.find_machine_by_code(user.factory_id, payload.machine_code) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Machine code '{payload.machine_code}' already exists in this factory.",
        )
    record = MachineRecord(
        id=f"mch-{uuid.uuid4().hex[:8]}",
        factory_id=user.factory_id,
        machine_code=payload.machine_code.strip().upper(),
        name=payload.name.strip(),
        category=payload.category.strip(),
        location_zone=payload.location_zone.strip(),
        status=payload.status.strip().upper(),
        keyterms=[t.strip() for t in payload.keyterms if t.strip()][:50],
        downtime_cost_per_hour_inr=payload.downtime_cost_per_hour_inr,
        created_at=utc_now(),
    )
    store.machines[record.id] = record
    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="MACHINE_CREATED",
        entity_type="machine",
        entity_id=record.id,
        payload={
            "machine_code": record.machine_code,
            "downtime_cost_per_hour_inr": record.downtime_cost_per_hour_inr,
        },
    )
    return store.to_machine_public(record)


@router.patch("/{machine_id}", response_model=MachinePublic)
def update_machine(
    machine_id: str,
    payload: MachineUpdate,
    user: Annotated[UserRecord, Depends(require_roles(UserRole.FACTORY_ADMIN))],
    store: Annotated[InMemoryFactoryStore, Depends(get_store)],
) -> MachinePublic:
    machine = store.get_machine(user.factory_id, machine_id)
    if machine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Machine not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        if field_name == "keyterms" and value is not None:
            setattr(machine, field_name, [t.strip() for t in value if t.strip()][:50])
        else:
            setattr(machine, field_name, value)

    store.add_audit_event(
        factory_id=user.factory_id,
        actor=user,
        event_type="MACHINE_UPDATED",
        entity_type="machine",
        entity_id=machine.id,
        payload=updates,
    )
    return store.to_machine_public(machine)
