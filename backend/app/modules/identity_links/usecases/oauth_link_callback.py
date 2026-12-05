from app.core.enums import OAuthProvider
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.cabinet_auth import CabinetOAuthCallbackUseCase, telegram_profile_from_oauth
from app.modules.identity_links.dto import (
    IdentityClaimDto,
    IdentityKind,
    LinkResultDto,
    OAuthLinkCallbackDto,
    identity_kind_for,
)
from app.modules.identity_links.linker import IdentityLinker
from app.modules.users import UserDto


class OAuthLinkCallbackUseCase(UseCase[OAuthLinkCallbackDto, LinkResultDto, UserDto]):
    required_permission = Permission.PUBLIC

    def __init__(
        self, cabinet_oauth_callback_use_case: CabinetOAuthCallbackUseCase, linker: IdentityLinker
    ) -> None:
        self._cabinet_oauth_callback_use_case = cabinet_oauth_callback_use_case
        self._linker = linker

    async def _execute(self, user: UserDto, data: OAuthLinkCallbackDto) -> LinkResultDto:
        profile = await self._cabinet_oauth_callback_use_case.fetch_profile(
            data.provider, data.code, data.state, data.binding, link_user_id=user.id
        )
        if data.provider is OAuthProvider.TELEGRAM:
            claim = IdentityClaimDto(
                kind=IdentityKind.TELEGRAM, telegram=telegram_profile_from_oauth(profile)
            )
        else:
            claim = IdentityClaimDto(kind=identity_kind_for(data.provider), oauth=profile)
        return await self._linker.link(user, claim, data.client_ip)
