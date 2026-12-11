from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.db.uow import UnitOfWork
from app.core.utils.time import datetime_now
from app.modules.settings.dto import CabinetAuthSettingsDto
from app.modules.users.dto import CreateUserDto
from app.modules.users.repository import UserRepository


async def test_find_review_account_returns_the_live_flagged_user(
    user_repository: UserRepository, uow: UnitOfWork
) -> None:
    async with uow:
        await user_repository.create(CreateUserDto(name="customer"))
        review = await user_repository.create(CreateUserDto(name="review", is_review_account=True))

        found = await user_repository.find_review_account()

    assert found is not None
    assert (found.id, found.is_review_account) == (review.id, True)


async def test_find_review_account_ignores_deleted(
    user_repository: UserRepository, uow: UnitOfWork
) -> None:
    async with uow:
        review = await user_repository.create(CreateUserDto(name="review", is_review_account=True))
        await user_repository.anonymize(review.id)

        assert await user_repository.find_review_account() is None


async def test_second_live_review_account_is_refused(
    user_repository: UserRepository, uow: UnitOfWork
) -> None:
    with pytest.raises(IntegrityError):
        async with uow:
            await user_repository.create(CreateUserDto(name="one", is_review_account=True))
            await user_repository.create(CreateUserDto(name="two", is_review_account=True))


def test_review_access_active_only_before_expiry() -> None:
    now = datetime_now()
    settings = CabinetAuthSettingsDto(
        review_login="review-abc123",
        review_password="secret",  # type: ignore[arg-type]
        review_expires_at=now + timedelta(days=1),
    )

    assert settings.is_review_access_active(now) is True
    assert settings.is_review_access_active(now + timedelta(days=2)) is False
    assert CabinetAuthSettingsDto().is_review_access_active(now) is False
