from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import PrimaryGuideDto
from app.modules.connect_guide.repository import ConnectGuideRepository


class GetConnectGuideUseCase(UseCase[None, PrimaryGuideDto]):
    required_permission = Permission.CONNECT_GUIDE_VIEW

    def __init__(self, connect_guide_repository: ConnectGuideRepository, uow: UnitOfWork) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: None) -> PrimaryGuideDto:
        async with self._uow:
            settings = await self._connect_guide_repository.get_settings()
            primary = await self._connect_guide_repository.get_or_create_primary()
        return PrimaryGuideDto(
            enabled=settings.enabled, catalog=primary.catalog, is_default=primary.is_builtin
        )
