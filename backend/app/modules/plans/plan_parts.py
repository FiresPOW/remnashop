from app.core.actor import Actor
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission, PermissionPolicy
from app.modules.plans.dto import (
    PlanDto,
    PlanPartsDto,
    SetPlanDurationsDto,
    UpdatePlanAccessDto,
    UpdatePlanSquadsDto,
)
from app.modules.plans.events import PlanChangedEvent
from app.modules.plans.repository import PlanRepository


def require_part_permissions(actor: Actor, parts: PlanPartsDto) -> None:
    for part, permission in (
        (parts.durations, Permission.PLANS_DURATIONS_MANAGE),
        (parts.squads, Permission.PLANS_SQUADS_MANAGE),
        (parts.access, Permission.PLANS_ACCESS_MANAGE),
    ):
        if part is not None:
            PermissionPolicy.require(actor, permission)


async def save_parts(
    repository: PlanRepository,
    event_publisher: EventPublisher,
    actor: Actor,
    plan: PlanDto,
    parts: PlanPartsDto,
) -> PlanDto:
    if parts.durations is not None:
        plan = await repository.set_durations(
            SetPlanDurationsDto(plan_id=plan.id, durations=parts.durations)
        )
        await event_publisher.publish(
            PlanChangedEvent(actor=actor, action="durations", plan_id=plan.id)
        )
    if parts.squads is not None:
        plan = await repository.update_squads(
            UpdatePlanSquadsDto(
                plan_id=plan.id,
                internal_squads=parts.squads.internal_squads,
                external_squad=parts.squads.external_squad,
            )
        )
        await event_publisher.publish(
            PlanChangedEvent(actor=actor, action="squads", plan_id=plan.id)
        )
    if parts.access is not None:
        plan = await repository.update_access(
            UpdatePlanAccessDto(
                plan_id=plan.id,
                availability=parts.access.availability,
                allowed_telegram_ids=parts.access.allowed_telegram_ids,
                allowed_emails=parts.access.allowed_emails,
            )
        )
        await event_publisher.publish(
            PlanChangedEvent(actor=actor, action="access", plan_id=plan.id)
        )
    return plan
