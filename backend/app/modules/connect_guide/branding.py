import base64
import re
from typing import Final, Optional

from app.core.db.uow import UnitOfWork
from app.core.exceptions import NotFoundError
from app.core.utils.image import shrink_to_png
from app.modules.connect_guide.dto import PanelBrandingDto
from app.modules.settings import (
    AppearanceImageKind,
    AppearanceTarget,
    GetPublicAppearanceImageUseCase,
    SettingsRepository,
)

# the subscription page sends the whole config to every browser that opens it:
# a bigger logo is shrunk, one still too big stays out
LOGO_INLINE_MAX_BYTES: Final[int] = 64 * 1024
# the page shows the logo at about 40px: enough for a 3x screen
LOGO_INLINE_SIDE: Final[int] = 256
# the panel refuses a config whose supportUrl isn't a URL
_URL: Final[re.Pattern[str]] = re.compile(r"^https?://\S+$")


class ShopBranding:
    """The web cabinet's name and logo and the shop's support link, as the panel config's branding.
    The logo goes inline as a data URI: a link to it would name the shop's own address."""

    def __init__(
        self,
        settings_repository: SettingsRepository,
        appearance_image: GetPublicAppearanceImageUseCase,
        uow: UnitOfWork,
    ) -> None:
        self._settings_repository = settings_repository
        self._appearance_image = appearance_image
        self._uow = uow

    async def read(self) -> PanelBrandingDto:
        async with self._uow:
            appearance = await self._settings_repository.get_appearance_settings(
                AppearanceTarget.CABINET
            )
            shop = await self._settings_repository.get_shop_settings()
        support = shop.support_link
        return PanelBrandingDto(
            title=appearance.brand_name,
            logo_url=await self._logo() if appearance.has_logo else None,
            support_url=support if support and _URL.match(support) else None,
        )

    async def _logo(self) -> Optional[str]:
        try:
            image = await self._appearance_image.execute(
                AppearanceTarget.CABINET, AppearanceImageKind.LOGO
            )
        except NotFoundError:
            return None
        data, content_type = image.data, image.content_type
        if len(data) > LOGO_INLINE_MAX_BYTES:
            data, content_type = shrink_to_png(data, LOGO_INLINE_SIDE) or b"", "image/png"
        if not data or len(data) > LOGO_INLINE_MAX_BYTES:
            return None
        return f"data:{content_type};base64,{base64.b64encode(data).decode()}"
