from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentGatewayDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.repository import GatewayRepository


class ClearRecommendedGatewayUseCase(UseCase[None, list[PaymentGatewayDto]]):
    required_permission = Permission.GATEWAYS_RECOMMENDED_CLEAR

    def __init__(
        self,
        gateway_repository: GatewayRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._gateway_repository = gateway_repository
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: None) -> list[PaymentGatewayDto]:
        async with self._uow:
            await self._gateway_repository.clear_recommended()
            await self._event_publisher.publish(
                GatewayChangedEvent(
                    actor=actor,
                    action="recommend",
                    changed_fields=["is_recommended", "recommended_method"],
                )
            )
            gateways = await self._gateway_repository.get_all()
        logger.info(f"{actor.log} Cleared recommended gateway")
        return gateways
