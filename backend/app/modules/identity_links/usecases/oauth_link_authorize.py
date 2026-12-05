from app.core.enums import OAuthProvider
from app.core.error_codes import ErrorCode
from app.core.exceptions import PermissionDeniedError
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.cabinet_auth import CabinetOAuthAuthorizeUseCase, InviteCodesDto
from app.modules.identity_links.dto import can_edit_identity, identity_kind_for
from app.modules.users import UserDto


class OAuthLinkAuthorizeUseCase(UseCase[OAuthProvider, tuple[str, str], UserDto]):
    required_permission = Permission.PUBLIC

    def __init__(self, cabinet_oauth_authorize_use_case: CabinetOAuthAuthorizeUseCase) -> None:
        self._cabinet_oauth_authorize_use_case = cabinet_oauth_authorize_use_case

    async def _execute(self, user: UserDto, provider: OAuthProvider) -> tuple[str, str]:
        if user.is_review_account:
            raise PermissionDeniedError(
                "Not available to the site review account",
                code=ErrorCode.REVIEW_ACCOUNT_RESTRICTED,
            )
        if not can_edit_identity(user, identity_kind_for(provider)):
            raise PermissionDeniedError(
                "Staff change this sign-in method in the dashboard",
                code=ErrorCode.PERMISSION_DENIED,
            )
        return await self._cabinet_oauth_authorize_use_case.execute(
            provider, InviteCodesDto(), link_user_id=user.id
        )
