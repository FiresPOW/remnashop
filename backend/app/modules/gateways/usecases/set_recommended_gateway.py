from typing import Optional

from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.enums import PaymentGatewayType, PaymentMethodKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentGatewayDto, SetRecommendedGatewayDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.gateway_settings import yookassa_payment_methods
from app.modules.gateways.repository import GatewayRepository


class SetRecommendedGatewayUseCase(UseCase[SetRecommendedGatewayDto, list[PaymentGatewayDto]]):
    required_permission = Permission.GATEWAYS_RECOMMENDED_SET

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
        self, actor: Actor, data: SetRecommendedGatewayDto
    ) -> list[PaymentGatewayDto]:
        async with self._uow:
            # one row per method only for YooKassa; an empty list is its one full-page row
            offered: list[Optional[PaymentMethodKind]] = [None]
            if data.type is PaymentGatewayType.YOOKASSA:
                settings = await self._gateway_repository.get_raw_settings(data.type)
                offered = yookassa_payment_methods(settings) or offered
            if data.method not in offered:
                raise ValidationError(
                    "The gateway doesn't offer this payment method",
                    code=ErrorCode.GATEWAY_RECOMMENDED_METHOD_INVALID,
                )
            await self._gateway_repository.clear_recommended()
            await self._gateway_repository.set_recommended(data.type, data.method)
            await self._event_publisher.publish(
                GatewayChangedEvent(
                    actor=actor,
                    action="recommend",
                    gateway_type=data.type,
                    changed_fields=["is_recommended", "recommended_method"],
                )
            )
            gateways = await self._gateway_repository.get_all()
        logger.info(f"{actor.log} Set recommended gateway '{data.type.value}'")
        return gateways
