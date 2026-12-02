import base64
import os
from io import BytesIO
from typing import Optional

from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import NotFoundError
from app.modules.connect_guide.branding import (
    LOGO_INLINE_MAX_BYTES,
    LOGO_INLINE_SIDE,
    ShopBranding,
)
from app.modules.connect_guide.dto import PanelBrandingDto
from app.modules.settings import (
    AppearanceImageKind,
    AppearanceTarget,
    GetPublicAppearanceImageUseCase,
    SettingsRepository,
)
from app.modules.settings.dto import (
    AppearanceImageDto,
    UpdateAppearanceSettingsDto,
    UpdateShopSettingsDto,
)

_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"/>'


class _Image(GetPublicAppearanceImageUseCase):
    def __init__(self, data: Optional[bytes]) -> None:
        self.data = data

    async def execute(
        self, target: AppearanceTarget, kind: AppearanceImageKind
    ) -> AppearanceImageDto:
        if self.data is None:
            raise NotFoundError("no logo", code=ErrorCode.APPEARANCE_IMAGE_NOT_SET)
        return AppearanceImageDto(data=self.data, content_type="image/svg+xml")


async def _branding(
    session: AsyncSession, uow: UnitOfWork, logo: Optional[bytes]
) -> PanelBrandingDto:
    return await ShopBranding(SettingsRepository(session), _Image(logo), uow).read()


async def _set(session: AsyncSession, **shop: Optional[str]) -> None:
    repository = SettingsRepository(session)
    await repository.update_appearance_settings(
        UpdateAppearanceSettingsDto(target=AppearanceTarget.CABINET, brand_name="My VPN")
    )
    await repository.set_appearance_image(
        AppearanceTarget.CABINET, AppearanceImageKind.LOGO, "image/svg+xml", "svg"
    )
    await repository.update_shop_settings(UpdateShopSettingsDto(**shop, fields_set=frozenset(shop)))  # type: ignore[arg-type]


async def test_reads_the_cabinet_brand_and_the_support_link(
    session: AsyncSession, uow: UnitOfWork
) -> None:
    await _set(session, support_telegram="my_support")
    branding = await _branding(session, uow, _SVG)
    assert branding.title == "My VPN"
    assert branding.support_url == "https://t.me/my_support"
    assert branding.logo_url == "data:image/svg+xml;base64," + base64.b64encode(_SVG).decode()


async def test_leaves_out_what_the_panel_would_refuse_or_can_not_carry(
    session: AsyncSession, uow: UnitOfWork
) -> None:
    await _set(session, support_url="support@example.com")
    branding = await _branding(session, uow, b"x" * (LOGO_INLINE_MAX_BYTES + 1))
    assert branding.title == "My VPN"
    assert branding.support_url is None
    assert branding.logo_url is None


async def test_nothing_set_keeps_the_panel_s_branding(
    session: AsyncSession, uow: UnitOfWork
) -> None:
    assert await _branding(session, uow, None) == PanelBrandingDto()


async def test_a_big_raster_logo_is_shrunk_to_fit(session: AsyncSession, uow: UnitOfWork) -> None:
    await _set(session)
    out = BytesIO()
    # noise doesn't compress: 1024px of it is megabytes
    Image.frombytes("L", (1024, 512), os.urandom(1024 * 512)).save(out, format="PNG")
    assert len(out.getvalue()) > LOGO_INLINE_MAX_BYTES
    logo = (await _branding(session, uow, out.getvalue())).logo_url
    assert logo is not None and logo.startswith("data:image/png;base64,")
    with Image.open(BytesIO(base64.b64decode(logo.split(",", 1)[1]))) as shrunk:
        assert shrunk.size == (LOGO_INLINE_SIDE, LOGO_INLINE_SIDE // 2)


async def test_a_cmyk_jpeg_logo_is_shrunk_too(session: AsyncSession, uow: UnitOfWork) -> None:
    await _set(session)
    out = BytesIO()
    ramp = Image.linear_gradient("L").resize((1024, 1024))
    black = Image.new("L", ramp.size, 0)
    Image.merge("CMYK", (ramp, ramp.rotate(90), ramp.rotate(180), black)).save(
        out, format="JPEG", quality=100
    )
    assert len(out.getvalue()) > LOGO_INLINE_MAX_BYTES
    logo = (await _branding(session, uow, out.getvalue())).logo_url
    assert logo is not None and logo.startswith("data:image/png;base64,")
