from decimal import Decimal
from typing import Final, Optional

from loguru import logger

from app.core.actor import Actor
from app.core.constants import MAX_MARKUP_PERCENT
from app.core.db.uow import UnitOfWork
from app.core.enums import PaymentMethodKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentMethodMarkupDto, SetGatewayMarkupsDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.gateway_settings import markup_method
from app.modules.gateways.repository import GatewayRepository

_PERCENT_STEP: Final[Decimal] = Decimal("0.01")


class SetGatewayMarkupsUseCase(UseCase[SetGatewayMarkupsDto, list[PaymentMethodMarkupDto]]):
    """The gateway's markups become exactly the ones given; a row left out is taken off."""

    required_permission = Permission.GATEWAYS_MARKUPS_SET

    def __init__(
        self,
        gateway_repository: GatewayRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._gateway_repository = gateway_repository
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(
        self, actor: Actor, data: SetGatewayMarkupsDto
    ) -> list[PaymentMethodMarkupDto]:
        wanted: dict[Optional[PaymentMethodKind], Decimal] = {}
        for markup in data.markups:
            percent = markup.percent
            if not 0 < percent <= MAX_MARKUP_PERCENT or percent != percent.quantize(_PERCENT_STEP):
                raise ValidationError(
                    f"Markup must be 0.01..{MAX_MARKUP_PERCENT} with at most two decimals",
                    code=ErrorCode.MARKUP_PERCENT_INVALID,
                )
            method = markup_method(data.gateway_type, markup.method)
            if method in wanted:
                raise ValidationError(
                    "Each payment method takes one markup", code=ErrorCode.MARKUP_METHOD_DUPLICATE
                )
            wanted[method] = percent

        async with self._uow:
            saved = {
                markup.method: markup.percent
                for markup in await self._gateway_repository.list_markups()
                if markup.gateway_type is data.gateway_type
            }
            for method in saved.keys() - wanted.keys():
                await self._gateway_repository.delete_markup(data.gateway_type, method)
                await self._publish(actor, data, method, None)
            for method, percent in wanted.items():
                if saved.get(method) == percent:
                    continue
                await self._gateway_repository.set_markup(data.gateway_type, method, percent)
                await self._publish(actor, data, method, percent)
            markups = await self._gateway_repository.list_markups()
        logger.info(f"{actor.log} Set markups on '{data.gateway_type.value}'")
        return markups

    async def _publish(
        self,
        actor: Actor,
        data: SetGatewayMarkupsDto,
        method: Optional[PaymentMethodKind],
        percent: Optional[Decimal],
    ) -> None:
        await self._event_publisher.publish(
            GatewayChangedEvent(
                actor=actor,
                action="markup",
                gateway_type=data.gateway_type,
                method=method,
                percent=None if percent is None else str(percent),
            )
        )
