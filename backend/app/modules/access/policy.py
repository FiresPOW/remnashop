from app.core.enums import AccessMode
from app.modules.settings import AccessSettingsDto
from app.modules.users import UserDto


def is_restricted_for(user: UserDto, settings: AccessSettingsDto) -> bool:
    # the site review account checks the shop for a payment provider, so a closed shop lets it in
    return (
        settings.mode is AccessMode.RESTRICTED
        and not user.is_privileged
        and not user.is_review_account
    )
