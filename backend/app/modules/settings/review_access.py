from typing import Final

from app.core.config import AppConfig
from app.core.enums import AccessMode
from app.core.utils.time import datetime_now
from app.modules.settings.dto import AccessSettingsDto, CabinetAuthSettingsDto, ReviewAccessDto

_REVIEW_PATH: Final[str] = "/login/review"


def review_access_view(
    settings: CabinetAuthSettingsDto,
    access: AccessSettingsDto,
    config: AppConfig,
    account_exists: bool,
) -> ReviewAccessDto:
    cabinet_url = config.cabinet.url
    return ReviewAccessDto(
        # a deleted account signs nobody in, whatever the settings still hold
        enabled=account_exists and settings.is_review_access_active(datetime_now()),
        url=f"{cabinet_url}{_REVIEW_PATH}" if cabinet_url else None,
        login=settings.review_login,
        password=(
            settings.review_password.get_secret_value() if settings.review_password else None
        ),
        expires_at=settings.review_expires_at,
        shop_restricted=access.mode is AccessMode.RESTRICTED,
    )
