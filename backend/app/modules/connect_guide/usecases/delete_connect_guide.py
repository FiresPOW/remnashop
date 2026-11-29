from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.events import ConnectGuideChangedEvent
from app.modules.connect_guide.repository import ConnectGuideRepository


class DeleteConnectGuideUseCase(UseCase[int, None]):
    required_permission = Permission.CONNECT_GUIDE_DELETE

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: int) -> None:
        async with self._uow:
            guide = await self._connect_guide_repository.get_by_id(data)
            if guide.is_primary:
                raise ConflictError(
                    "The main connect guide can't be deleted",
                    code=ErrorCode.CONNECT_GUIDE_PRIMARY_LOCKED,
                )
            await self._connect_guide_repository.delete(data)
            await self._event_publisher.publish(
                ConnectGuideChangedEvent(actor=actor, action="delete", guide_id=data)
            )
        logger.info(f"{actor.log} Deleted connect guide '{data}'")
