from datetime import timedelta
from typing import Any

import pytest
from remnapy import RemnawaveSDK

from app.core.db.uow import UnitOfWork
from app.core.enums import Locale, Role
from app.core.error_codes import ErrorCode
from app.core.exceptions import NotFoundError
from app.core.utils.time import datetime_now
from app.modules.plans.repository import PlanRepository
from app.modules.subscriptions.dto import (
    LookupPanelUserDto,
    PanelCandidateState,
    PanelMatch,
)
from app.modules.subscriptions.repository import SubscriptionRepository
from app.modules.subscriptions.usecases import (
    GetUserPanelCandidatesUseCase,
    LookupPanelUserUseCase,
)
from app.modules.users.dto import CreateUserDto, UserDto
from app.modules.users.repository import UserRepository
from tests.fakes.panel_squads import FixedPanelSquads
from tests.fakes.remnawave import FakeUserStore, _user_payload, unused_sdk
from tests.modules.subscriptions.factories import create_subscription

OWNER = UserDto(login="owner", name="owner", role=Role.OWNER, language=Locale.EN)


def _panel_user(remnawave_user_id: int, **overrides: Any) -> dict[str, Any]:
    payload = _user_payload(
        user_id=remnawave_user_id,
        username=f"panel_{remnawave_user_id}",
        expire_at=datetime_now() + timedelta(days=30),
    )
    payload["createdAt"] = (datetime_now() - timedelta(days=2)).isoformat()
    payload.update(overrides)
    return payload


def _candidates(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    uow: UnitOfWork,
) -> GetUserPanelCandidatesUseCase:
    return GetUserPanelCandidatesUseCase(
        subscription_repository,
        user_repository,
        plan_repository,
        remnawave_sdk,
        FixedPanelSquads(),
        uow,
    )


def _lookup(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    uow: UnitOfWork,
) -> LookupPanelUserUseCase:
    return LookupPanelUserUseCase(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )


async def test_candidates_match_by_telegram_id_and_email_once(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    customer = await user_repository.create(
        CreateUserDto(name="c", telegram_id=92_001, email="c92001@example.com")
    )
    remnawave_store[92_001] = _panel_user(
        92_001, telegramId=92_001, email="c92001@example.com"
    )

    result = await _candidates(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, customer.id)

    assert result.subscriptions == []
    [candidate] = result.candidates
    assert candidate.remnawave_user_id == 92_001
    assert candidate.matched_by == [PanelMatch.TELEGRAM_ID, PanelMatch.EMAIL]
    assert candidate.state is PanelCandidateState.FREE
    assert candidate.plan_name == "Imported"


async def test_candidates_skip_the_panel_lookup_without_contacts(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    customer = await user_repository.create(CreateUserDto(name="nobody"))
    remnawave_store[92_002] = _panel_user(92_002)

    # any request reaching the panel fails the test
    result = await _candidates(
        subscription_repository,
        user_repository,
        plan_repository,
        unused_sdk(),
        uow,
    )(OWNER, customer.id)

    assert result.candidates == []


async def test_candidate_linked_to_another_user_is_locked(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    other = await create_subscription(
        subscription_repository, user_repository, telegram_id=92_013, remnawave_user_id=92_003
    )
    customer = await user_repository.create(CreateUserDto(name="c", telegram_id=92_003))
    remnawave_store[92_003] = _panel_user(92_003, telegramId=92_003)

    result = await _candidates(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, customer.id)

    [candidate] = result.candidates
    assert candidate.state is PanelCandidateState.LINKED_ELSEWHERE
    assert candidate.linked_user_id == other.user_id
    assert candidate.linked_subscription_id == other.id


async def test_candidate_with_a_deleted_subscription_is_free(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    gone = await create_subscription(
        subscription_repository, user_repository, telegram_id=92_014, remnawave_user_id=92_004
    )
    await subscription_repository.mark_deleted(gone.id)
    customer = await user_repository.create(CreateUserDto(name="c", telegram_id=92_004))
    remnawave_store[92_004] = _panel_user(92_004, telegramId=92_004)

    result = await _candidates(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, customer.id)

    assert [c.state for c in result.candidates] == [PanelCandidateState.FREE]


async def test_recent_candidate_is_marked(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    customer = await user_repository.create(CreateUserDto(name="c", telegram_id=92_005))
    remnawave_store[92_005] = _panel_user(
        92_005,
        telegramId=92_005,
        createdAt=(datetime_now() - timedelta(minutes=10)).isoformat(),
    )

    result = await _candidates(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, customer.id)

    assert [c.state for c in result.candidates] == [PanelCandidateState.RECENT]


async def test_subscription_gone_from_the_panel_is_missing(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    uow: UnitOfWork,
) -> None:
    subscription = await create_subscription(
        subscription_repository, user_repository, telegram_id=92_006, remnawave_user_id=92_006
    )

    result = await _candidates(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, subscription.user_id)

    [row] = result.subscriptions
    assert row.subscription.id == subscription.id
    assert row.diff.missing_in_panel is True
    assert result.candidates == []


async def test_own_panel_user_is_not_a_candidate(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    subscription = await create_subscription(
        subscription_repository, user_repository, telegram_id=92_007, remnawave_user_id=92_007
    )
    remnawave_store[92_007] = _panel_user(
        92_007, telegramId=92_007, expireAt=subscription.expire_at.isoformat()
    )

    result = await _candidates(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, subscription.user_id)

    assert [row.diff.missing_in_panel for row in result.subscriptions] == [False]
    assert result.candidates == []


async def test_lookup_finds_by_username_and_marks_own(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    subscription = await create_subscription(
        subscription_repository, user_repository, telegram_id=92_008, remnawave_user_id=92_008
    )
    remnawave_store[92_008] = _panel_user(92_008)

    found = await _lookup(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, LookupPanelUserDto(user_id=subscription.user_id, query="panel_92008"))

    assert found.remnawave_user_id == 92_008
    assert found.state is PanelCandidateState.LINKED_HERE
    assert found.linked_subscription_id == subscription.id
    assert found.matched_by == [PanelMatch.MANUAL]


async def test_lookup_finds_by_id(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    remnawave_store: FakeUserStore,
    uow: UnitOfWork,
) -> None:
    customer = await user_repository.create(CreateUserDto(name="c", telegram_id=92_009))
    remnawave_store[92_009] = _panel_user(92_009, telegramId=92_009)

    found = await _lookup(
        subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
    )(OWNER, LookupPanelUserDto(user_id=customer.id, query="92009"))

    assert found.state is PanelCandidateState.FREE
    assert found.matched_by == [PanelMatch.MANUAL, PanelMatch.TELEGRAM_ID]


async def test_lookup_unknown_is_not_found(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    uow: UnitOfWork,
) -> None:
    customer = await user_repository.create(CreateUserDto(name="c", telegram_id=92_010))

    with pytest.raises(NotFoundError) as caught:
        await _lookup(
            subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
        )(OWNER, LookupPanelUserDto(user_id=customer.id, query="nobody_here"))

    assert caught.value.code is ErrorCode.PANEL_USER_NOT_FOUND


async def test_candidates_hide_staff_from_admin(
    subscription_repository: SubscriptionRepository,
    user_repository: UserRepository,
    plan_repository: PlanRepository,
    remnawave_sdk: RemnawaveSDK,
    uow: UnitOfWork,
) -> None:
    admin = await user_repository.create(
        CreateUserDto(name="admin", telegram_id=92_011, role=Role.ADMIN)
    )
    staff = await user_repository.create(
        CreateUserDto(name="staff", telegram_id=92_012, role=Role.ADMIN)
    )

    with pytest.raises(NotFoundError):
        await _candidates(
            subscription_repository, user_repository, plan_repository, remnawave_sdk, uow
        )(admin, staff.id)
