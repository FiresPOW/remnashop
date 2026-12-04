from decimal import Decimal
from typing import Final

from loguru import logger

from app.core.actor import Actor
from app.core.constants import MAX_MARKUP_PERCENT
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentMethodMarkupDto, SetMarkupDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.gateway_settings import markup_method
from app.modules.gateways.repository import GatewayRepository

_PERCENT_STEP: Final[Decimal] = Decimal("0.01")


class SetMarkupUseCase(UseCase[SetMarkupDto, list[PaymentMethodMarkupDto]]):
    required_permission = Permission.GATEWAYS_MARKUPS_UPDATE

    def __init__(
        self,
        gateway_repository: GatewayRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._gateway_repository = gateway_repository
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: SetMarkupDto) -> list[PaymentMethodMarkupDto]:
        percent = data.percent
        if not 0 <= percent <= MAX_MARKUP_PERCENT or percent != percent.quantize(_PERCENT_STEP):
            raise ValidationError(
                f"Markup must be 0..{MAX_MARKUP_PERCENT} with at most two decimals",
                code=ErrorCode.MARKUP_PERCENT_INVALID,
            )
        method = markup_method(data.gateway_type, data.method)
        async with self._uow:
            if percent:
                await self._gateway_repository.set_markup(data.gateway_type, method, percent)
            else:
                await self._gateway_repository.delete_markup(data.gateway_type, method)
            await self._event_publisher.publish(
                GatewayChangedEvent(
                    actor=actor,
                    action="markup",
                    gateway_type=data.gateway_type,
                    method=method,
                    percent=str(percent),
                )
            )
            markups = await self._gateway_repository.list_markups()
        where = f"{data.gateway_type.value} {method.value}" if method else data.gateway_type.value
        logger.info(f"{actor.log} Set markup {percent}% on '{where}'")
        return markups
