from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import ClearMarkupDto, PaymentMethodMarkupDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.gateway_settings import markup_method
from app.modules.gateways.repository import GatewayRepository


class ClearMarkupUseCase(UseCase[ClearMarkupDto, list[PaymentMethodMarkupDto]]):
    required_permission = Permission.GATEWAYS_MARKUPS_CLEAR

    def __init__(
        self,
        gateway_repository: GatewayRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._gateway_repository = gateway_repository
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: ClearMarkupDto) -> list[PaymentMethodMarkupDto]:
        method = markup_method(data.gateway_type, data.method)
        async with self._uow:
            await self._gateway_repository.delete_markup(data.gateway_type, method)
            await self._event_publisher.publish(
                GatewayChangedEvent(
                    actor=actor, action="markup", gateway_type=data.gateway_type, method=method
                )
            )
            markups = await self._gateway_repository.list_markups()
        where = f"{data.gateway_type.value} {method.value}" if method else data.gateway_type.value
        logger.info(f"{actor.log} Cleared markup on '{where}'")
        return markups
