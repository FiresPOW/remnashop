from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import ConnectGuideListDto
from app.modules.connect_guide.repository import ConnectGuideRepository


class ListConnectGuidesUseCase(UseCase[None, ConnectGuideListDto]):
    required_permission = Permission.CONNECT_GUIDE_VIEW

    def __init__(self, connect_guide_repository: ConnectGuideRepository, uow: UnitOfWork) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: None) -> ConnectGuideListDto:
        async with self._uow:
            repository = self._connect_guide_repository
            await repository.get_or_create_primary()
            items = await repository.list()
            settings = await repository.get_settings()
        return ConnectGuideListDto(items=items, total=len(items), enabled=settings.enabled)
