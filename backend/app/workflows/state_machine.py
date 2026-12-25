"""Server-side work-order state machine with strict role and transition enforcement."""

from dataclasses import dataclass

from app.schemas.domain import UserRole, WorkOrderStatus


@dataclass(frozen=True)
class TransitionRule:
    allowed_roles: frozenset[UserRole]


_ALL_WORKFLOW_ADMINS = frozenset({UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN})

TRANSITIONS: dict[tuple[WorkOrderStatus, WorkOrderStatus], TransitionRule] = {
    (WorkOrderStatus.DRAFT, WorkOrderStatus.NEEDS_CLARIFICATION): TransitionRule(
        frozenset({UserRole.OPERATOR, UserRole.SUPERVISOR})
    ),
    (WorkOrderStatus.DRAFT, WorkOrderStatus.SUBMITTED): TransitionRule(
        frozenset({UserRole.OPERATOR})
    ),
    (WorkOrderStatus.DRAFT, WorkOrderStatus.CANCELLED): TransitionRule(
        frozenset({UserRole.OPERATOR, UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN})
    ),
    (WorkOrderStatus.NEEDS_CLARIFICATION, WorkOrderStatus.DRAFT): TransitionRule(
        frozenset({UserRole.OPERATOR})
    ),
    (WorkOrderStatus.NEEDS_CLARIFICATION, WorkOrderStatus.CANCELLED): TransitionRule(
        frozenset({UserRole.OPERATOR, UserRole.SUPERVISOR, UserRole.FACTORY_ADMIN})
    ),
    (WorkOrderStatus.SUBMITTED, WorkOrderStatus.PENDING_APPROVAL): TransitionRule(
        frozenset({UserRole.OPERATOR, UserRole.SUPERVISOR})
    ),
    (WorkOrderStatus.SUBMITTED, WorkOrderStatus.CANCELLED): TransitionRule(_ALL_WORKFLOW_ADMINS),
    (WorkOrderStatus.PENDING_APPROVAL, WorkOrderStatus.APPROVED): TransitionRule(
        frozenset({UserRole.SUPERVISOR})
    ),
    (WorkOrderStatus.PENDING_APPROVAL, WorkOrderStatus.REJECTED): TransitionRule(
        frozenset({UserRole.SUPERVISOR})
    ),
    (WorkOrderStatus.PENDING_APPROVAL, WorkOrderStatus.NEEDS_CLARIFICATION): TransitionRule(
        frozenset({UserRole.SUPERVISOR})
    ),
    (WorkOrderStatus.PENDING_APPROVAL, WorkOrderStatus.CANCELLED): TransitionRule(
        _ALL_WORKFLOW_ADMINS
    ),
    (WorkOrderStatus.APPROVED, WorkOrderStatus.ASSIGNED): TransitionRule(_ALL_WORKFLOW_ADMINS),
    (WorkOrderStatus.APPROVED, WorkOrderStatus.CANCELLED): TransitionRule(_ALL_WORKFLOW_ADMINS),
    (WorkOrderStatus.ASSIGNED, WorkOrderStatus.IN_PROGRESS): TransitionRule(
        frozenset({UserRole.TECHNICIAN})
    ),
    (WorkOrderStatus.ASSIGNED, WorkOrderStatus.ASSIGNED): TransitionRule(_ALL_WORKFLOW_ADMINS),
    (WorkOrderStatus.ASSIGNED, WorkOrderStatus.CANCELLED): TransitionRule(_ALL_WORKFLOW_ADMINS),
    (WorkOrderStatus.IN_PROGRESS, WorkOrderStatus.PENDING_VERIFICATION): TransitionRule(
        frozenset({UserRole.TECHNICIAN})
    ),
    (WorkOrderStatus.PENDING_VERIFICATION, WorkOrderStatus.CLOSED): TransitionRule(
        frozenset({UserRole.SUPERVISOR})
    ),
    (WorkOrderStatus.PENDING_VERIFICATION, WorkOrderStatus.IN_PROGRESS): TransitionRule(
        frozenset({UserRole.SUPERVISOR})
    ),
}

OPEN_WORK_ORDER_STATUSES: frozenset[WorkOrderStatus] = frozenset(
    {
        WorkOrderStatus.DRAFT,
        WorkOrderStatus.NEEDS_CLARIFICATION,
        WorkOrderStatus.SUBMITTED,
        WorkOrderStatus.PENDING_APPROVAL,
        WorkOrderStatus.APPROVED,
        WorkOrderStatus.ASSIGNED,
        WorkOrderStatus.IN_PROGRESS,
        WorkOrderStatus.PENDING_VERIFICATION,
    }
)


class InvalidTransitionError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def validate_transition(
    current_status: WorkOrderStatus,
    target_status: WorkOrderStatus,
    actor_role: UserRole,
) -> None:
    """Validate that (current -> target) is permitted for actor_role."""
    rule = TRANSITIONS.get((current_status, target_status))
    if rule is None:
        raise InvalidTransitionError(
            f"Transition {current_status.value} -> {target_status.value} is not allowed.",
            status_code=409,
        )
    if actor_role not in rule.allowed_roles:
        raise InvalidTransitionError(
            f"Role {actor_role.value} cannot perform "
            f"{current_status.value} -> {target_status.value}.",
            status_code=403,
        )
