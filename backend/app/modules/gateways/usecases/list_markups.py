from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentMethodMarkupDto
from app.modules.gateways.repository import GatewayRepository


class ListMarkupsUseCase(UseCase[None, list[PaymentMethodMarkupDto]]):
    required_permission = Permission.GATEWAYS_MARKUPS_VIEW

    def __init__(self, gateway_repository: GatewayRepository, uow: UnitOfWork) -> None:
        self._gateway_repository = gateway_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: None) -> list[PaymentMethodMarkupDto]:
        async with self._uow:
            return await self._gateway_repository.list_markups()
