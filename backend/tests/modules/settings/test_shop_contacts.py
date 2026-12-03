from typing import Optional

import pytest

from app.core.db.uow import UnitOfWork
from app.core.enums import AccessMode
from app.modules.settings.dto import (
    ShopContactsDto,
    UpdateAccessSettingsDto,
    UpdateBotSettingsDto,
    UpdateShopSettingsDto,
)
from app.modules.settings.repository import SettingsRepository
from app.modules.settings.usecases import GetShopContactsUseCase


@pytest.fixture
async def use_case(
    settings_repository: SettingsRepository, uow: UnitOfWork, monkeypatch: pytest.MonkeyPatch
) -> GetShopContactsUseCase:
    async def _username(token: str, proxy: object) -> Optional[str]:
        return "shop_bot"

    monkeypatch.setattr("app.modules.settings.telegram_status.fetch_bot_username", _username)
    async with uow:
        await settings_repository.update_bot_settings(
            UpdateBotSettingsDto(token="123:abc", secret_token="s")
        )
        await settings_repository.update_shop_settings(
            UpdateShopSettingsDto(
                support_telegram="shop_support", fields_set=frozenset({"support_telegram"})
            )
        )
    return GetShopContactsUseCase(settings_repository, uow)


async def _set_access(
    settings_repository: SettingsRepository, uow: UnitOfWork, **access: object
) -> None:
    async with uow:
        await settings_repository.update_access_settings(UpdateAccessSettingsDto(**access))  # type: ignore[arg-type]


async def test_an_open_shop_names_its_bot_and_support(use_case: GetShopContactsUseCase) -> None:
    assert await use_case.execute() == ShopContactsDto(
        bot_username="shop_bot",
        support_url="https://t.me/shop_support",
        service_open=True,
        purchases_open=True,
    )


async def test_payments_off_closes_purchases_only(
    use_case: GetShopContactsUseCase, settings_repository: SettingsRepository, uow: UnitOfWork
) -> None:
    await _set_access(settings_repository, uow, payments_enabled=False)
    contacts = await use_case.execute()
    assert contacts.service_open and not contacts.purchases_open
    assert contacts.bot_username == "shop_bot"


@pytest.mark.parametrize("mode", [AccessMode.PUBLIC, AccessMode.INVITED])
async def test_registration_modes_keep_everything(
    use_case: GetShopContactsUseCase,
    settings_repository: SettingsRepository,
    uow: UnitOfWork,
    mode: AccessMode,
) -> None:
    await _set_access(settings_repository, uow, mode=mode, registration_enabled=False)
    contacts = await use_case.execute()
    assert contacts.service_open and contacts.purchases_open
    assert contacts.bot_username == "shop_bot"


async def test_a_restricted_shop_names_only_its_support(
    use_case: GetShopContactsUseCase, settings_repository: SettingsRepository, uow: UnitOfWork
) -> None:
    await _set_access(settings_repository, uow, mode=AccessMode.RESTRICTED)
    assert await use_case.execute() == ShopContactsDto(
        bot_username=None,
        support_url="https://t.me/shop_support",
        service_open=False,
        purchases_open=False,
    )
