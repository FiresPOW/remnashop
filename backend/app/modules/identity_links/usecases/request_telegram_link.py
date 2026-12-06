from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.cabinet_auth import DeeplinkTicketDto, InviteCodesDto, RequestDeeplinkUseCase
from app.modules.users import UserDto


class RequestTelegramLinkUseCase(UseCase[None, DeeplinkTicketDto, UserDto]):
    """The same bot link as sign-in, but its start token remembers who asked to link."""

    required_permission = Permission.PUBLIC

    def __init__(self, request_deeplink_use_case: RequestDeeplinkUseCase) -> None:
        self._request_deeplink_use_case = request_deeplink_use_case

    async def _execute(self, user: UserDto, data: None) -> DeeplinkTicketDto:
        return await self._request_deeplink_use_case.execute(InviteCodesDto(), link_user_id=user.id)
