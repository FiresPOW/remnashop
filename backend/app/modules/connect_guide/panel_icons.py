# ruff: noqa: E501  (SVG path data)
"""Icons the shop writes into a panel config's svgLibrary (lucide-style, 24x24, stroke-only).

Keys are `remnashop` + PascalCase: the panel accepts only [A-Za-z] there, and the prefix tells our
entries from the ones the panel owner keeps.
"""

from typing import Final

from app.modules.connect_guide.catalog import PlatformId, StepIcon


def _svg(body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )


STEP_ICON_KEYS: Final[dict[StepIcon, str]] = {
    "download": "remnashopDownload",
    "plus": "remnashopPlus",
    "power": "remnashopPower",
    "settings": "remnashopSettings",
    "check": "remnashopCheck",
    "link": "remnashopLink",
    "qr": "remnashopQr",
    "info": "remnashopInfo",
    "shield": "remnashopShield",
    "globe": "remnashopGlobe",
}

PLATFORM_ICON_KEYS: Final[dict[PlatformId, str]] = {
    "ios": "remnashopPlatformIos",
    "android": "remnashopPlatformAndroid",
    "windows": "remnashopPlatformWindows",
    "macos": "remnashopPlatformMacos",
    "linux": "remnashopPlatformLinux",
    "androidtv": "remnashopPlatformAndroidtv",
    "appletv": "remnashopPlatformAppletv",
}

# by the button's `kind`
BUTTON_ICON_KEYS: Final[dict[str, str]] = {
    "external": "remnashopButtonExternal",
    "deep_link": "remnashopButtonLink",
    "copy_link": "remnashopButtonCopy",
}

_PHONE: Final[str] = (
    '<rect width="14" height="20" x="5" y="2" rx="2" ry="2"/><path d="M12 18h.01"/>'
)
_TV: Final[str] = (
    '<rect width="20" height="15" x="2" y="7" rx="2" ry="2"/><path d="m17 2-5 5-5-5"/>'
)
_MONITOR: Final[str] = (
    '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8M12 17v4"/>'
)

PANEL_SVG_LIBRARY: Final[dict[str, str]] = {
    key: _svg(body)
    for key, body in {
        STEP_ICON_KEYS[
            "download"
        ]: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
        STEP_ICON_KEYS["plus"]: '<path d="M5 12h14"/><path d="M12 5v14"/>',
        STEP_ICON_KEYS["power"]: '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/>',
        STEP_ICON_KEYS[
            "settings"
        ]: '<path d="M20 7h-9"/><path d="M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
        STEP_ICON_KEYS["check"]: '<path d="M20 6 9 17l-5-5"/>',
        STEP_ICON_KEYS[
            "link"
        ]: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
        STEP_ICON_KEYS[
            "qr"
        ]: '<rect width="5" height="5" x="3" y="3" rx="1"/><rect width="5" height="5" x="16" y="3" rx="1"/><rect width="5" height="5" x="3" y="16" rx="1"/><path d="M21 16h-3a2 2 0 0 0-2 2v3"/><path d="M21 21v.01"/><path d="M12 7v3a2 2 0 0 1-2 2H7"/><path d="M3 12h.01"/><path d="M12 3h.01"/><path d="M12 16v.01"/><path d="M16 12h1"/><path d="M21 12v.01"/><path d="M12 21v-1"/>',
        STEP_ICON_KEYS[
            "info"
        ]: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
        STEP_ICON_KEYS[
            "shield"
        ]: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
        STEP_ICON_KEYS[
            "globe"
        ]: '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
        PLATFORM_ICON_KEYS["ios"]: _PHONE,
        PLATFORM_ICON_KEYS["android"]: _PHONE,
        PLATFORM_ICON_KEYS["windows"]: _MONITOR,
        PLATFORM_ICON_KEYS[
            "macos"
        ]: '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M2 17h20M8 21h8"/>',
        PLATFORM_ICON_KEYS["linux"]: '<path d="m4 17 6-6-6-6"/><path d="M12 19h8"/>',
        PLATFORM_ICON_KEYS["androidtv"]: _TV,
        PLATFORM_ICON_KEYS["appletv"]: _TV,
        BUTTON_ICON_KEYS[
            "external"
        ]: '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
        BUTTON_ICON_KEYS[
            "deep_link"
        ]: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
        BUTTON_ICON_KEYS[
            "copy_link"
        ]: '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    }.items()
}
