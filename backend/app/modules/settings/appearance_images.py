import math
from dataclasses import dataclass
from typing import Final

from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.utils.image import matches_image_magic_bytes, read_image_size, read_svg_size
from app.modules.settings.dto import AppearanceImageFormat, AppearanceImageKind


@dataclass(frozen=True, kw_only=True)
class _ImageLimits:
    min_side: int
    max_side: int
    max_bytes: int


_LIMITS_BY_KIND: Final[dict[AppearanceImageKind, _ImageLimits]] = {
    AppearanceImageKind.LOGO: _ImageLimits(min_side=128, max_side=1024, max_bytes=1024 * 1024),
    AppearanceImageKind.FAVICON: _ImageLimits(min_side=32, max_side=512, max_bytes=256 * 1024),
    # installed apps and push shades scale it up to 512 px
    AppearanceImageKind.APP_ICON: _ImageLimits(min_side=512, max_side=1024, max_bytes=1024 * 1024),
}

# Read cap for the upload route; the per-kind limit is enforced below.
MAX_APPEARANCE_IMAGE_SIZE_BYTES: Final[int] = max(
    limits.max_bytes for limits in _LIMITS_BY_KIND.values()
)

_FORMAT_BY_CONTENT_TYPE: Final[dict[str, AppearanceImageFormat]] = {
    "image/jpeg": AppearanceImageFormat.JPG,
    "image/png": AppearanceImageFormat.PNG,
    "image/webp": AppearanceImageFormat.WEBP,
    "image/svg+xml": AppearanceImageFormat.SVG,
}


# Vector: no pixel size to range-check, only the aspect ratio.
def _validate_svg(data: bytes) -> None:
    svg_size = read_svg_size(data)
    if svg_size is None:
        raise ValidationError(
            "SVG must be plain markup with a viewBox: no DOCTYPE, scripts or event handlers",
            code=ErrorCode.SVG_UNSAFE,
        )
    if not math.isclose(*svg_size, rel_tol=1e-3):
        raise ValidationError("Image must be square", code=ErrorCode.IMAGE_NOT_SQUARE)


def _validate_raster(
    data: bytes, image_format: AppearanceImageFormat, limits: _ImageLimits
) -> None:
    if not matches_image_magic_bytes(data, image_format.value):
        raise ValidationError(
            "File content does not match the declared image type",
            code=ErrorCode.IMAGE_CONTENT_MISMATCH,
        )
    size = read_image_size(data)
    if size is None:
        raise ValidationError(
            "Image file is corrupted or unreadable", code=ErrorCode.IMAGE_UNREADABLE
        )
    width, height = size
    if width != height:
        raise ValidationError("Image must be square", code=ErrorCode.IMAGE_NOT_SQUARE)
    if not limits.min_side <= width <= limits.max_side:
        raise ValidationError(
            f"Image must be between {limits.min_side} and {limits.max_side} px per side",
            code=ErrorCode.IMAGE_SIZE_OUT_OF_RANGE,
        )


def check_appearance_image(
    kind: AppearanceImageKind, content_type: str, data: bytes
) -> AppearanceImageFormat:
    limits = _LIMITS_BY_KIND[kind]
    if len(data) > limits.max_bytes:
        raise ValidationError(
            f"Image file is too large (max {limits.max_bytes // 1024} KB)",
            code=ErrorCode.IMAGE_TOO_LARGE,
        )
    image_format = _FORMAT_BY_CONTENT_TYPE.get(content_type)
    if image_format is None:
        raise ValidationError(
            f"Unsupported image content type: {content_type}",
            code=ErrorCode.IMAGE_UNSUPPORTED_TYPE,
        )
    if image_format == AppearanceImageFormat.SVG:
        _validate_svg(data)
    else:
        _validate_raster(data, image_format, limits)
    return image_format
