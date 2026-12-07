from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.enums import PaymentGatewayType
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentGatewayDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.repository import GatewayRepository


class ClearGatewayMinAmountUseCase(UseCase[PaymentGatewayType, PaymentGatewayDto]):
    required_permission = Permission.GATEWAYS_MIN_AMOUNT_CLEAR

    def __init__(
        self,
        gateway_repository: GatewayRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._gateway_repository = gateway_repository
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: PaymentGatewayType) -> PaymentGatewayDto:
        async with self._uow:
            before = await self._gateway_repository.find_min_amount(data)
            if before is None:
                return await self._gateway_repository.get_by_type(data)
            gateway = await self._gateway_repository.set_min_amount(data, None)
            await self._event_publisher.publish(
                GatewayChangedEvent(
                    actor=actor,
                    action="min_amount",
                    gateway_type=data,
                    previous_min_amount=str(before),
                )
            )
        logger.info(f"{actor.log} Cleared minimum amount on '{data.value}'")
        return gateway
