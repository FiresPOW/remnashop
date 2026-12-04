from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.plans.addon_repository import AddOnRepository
from app.modules.plans.dto import PriceBookDto
from app.modules.plans.price_book import build_price_book
from app.modules.plans.repository import PlanRepository
from app.modules.pricing import CurrencyRateChangedEvent, PricingRepository, UpdateCurrencyRateDto


class UpdateCurrencyRateUseCase(UseCase[UpdateCurrencyRateDto, PriceBookDto]):
    required_permission = Permission.PRICING_RATES_MANAGE

    def __init__(
        self,
        pricing_repository: PricingRepository,
        plan_repository: PlanRepository,
        addon_repository: AddOnRepository,
        uow: UnitOfWork,
        event_publisher: EventPublisher,
    ) -> None:
        self._pricing_repository = pricing_repository
        self._plan_repository = plan_repository
        self._addon_repository = addon_repository
        self._uow = uow
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: UpdateCurrencyRateDto) -> PriceBookDto:
        async with self._uow:
            # under the same lock update_rate takes, so the audited old rate is the replaced one
            await self._pricing_repository.lock_settings()
            rates = await self._pricing_repository.get_rate_table()
            if data.currency == rates.anchor and data.rate != 1:
                raise ValidationError(
                    "The anchor currency's rate is fixed at 1.0", code=ErrorCode.ANCHOR_RATE_FIXED
                )
            old_row = rates.for_currency(data.currency)
            await self._pricing_repository.update_rate(data)
            await self._event_publisher.publish(
                CurrencyRateChangedEvent(
                    actor=actor,
                    currency=data.currency,
                    old_rate=str(old_row.rate),
                    new_rate=str(data.rate),
                )
            )
        logger.info(f"{actor.log} Updated currency rate for '{data.currency}'")
        async with self._uow:
            return await build_price_book(
                self._plan_repository, self._addon_repository, self._pricing_repository
            )
