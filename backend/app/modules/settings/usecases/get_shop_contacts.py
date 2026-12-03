from typing import Optional

from app.core.db.uow import UnitOfWork
from app.core.enums import AccessMode
from app.modules.settings.dto import ShopContactsDto
from app.modules.settings.repository import SettingsRepository
from app.modules.settings.telegram_status import bot_username


class GetShopContactsUseCase:
    def __init__(self, settings_repository: SettingsRepository, uow: UnitOfWork) -> None:
        self._settings_repository = settings_repository
        self._uow = uow

    async def execute(self) -> ShopContactsDto:
        async with self._uow:
            access = await self._settings_repository.get_access_settings()
            shop = await self._settings_repository.get_shop_settings()
            bot = await self._settings_repository.get_bot_settings()
        open_ = access.mode is not AccessMode.RESTRICTED
        # outside the transaction: the network call must not hold a connection
        username: Optional[str] = await bot_username(bot) if open_ else None
        return ShopContactsDto(
            bot_username=username,
            support_url=shop.support_link,
            service_open=open_,
            purchases_open=open_ and access.payments_enabled,
        )
