"""The shop's connect guide catalog <-> a Remnawave subscription-page config.

Pure conversion; fetching and patching the config is the caller's job.
"""

import copy
import hashlib
import json
import re
from typing import Any, Final, Optional, Union

from pydantic import ValidationError

from app.core.enums import Locale
from app.modules.connect_guide.catalog import (
    SUBSCRIPTION_LINK_TOKEN,
    ConnectApp,
    ConnectCatalog,
    ConnectPlatform,
    ConnectStep,
    CopyLinkButton,
    DeepLinkButton,
    ExternalButton,
    PlatformId,
    StepIcon,
)
from app.modules.connect_guide.dto import ImportedCatalogDto, ImportSkipReason, SkippedItemDto
from app.modules.connect_guide.panel_icons import (
    BUTTON_ICON_KEYS,
    PANEL_SVG_LIBRARY,
    PLATFORM_ICON_KEYS,
    STEP_ICON_KEYS,
)

PANEL_PLATFORM_KEYS: Final[dict[PlatformId, str]] = {
    "ios": "ios",
    "android": "android",
    "windows": "windows",
    "macos": "macos",
    "linux": "linux",
    "androidtv": "androidTV",
    "appletv": "appleTV",
}

PLATFORM_NAMES: Final[dict[PlatformId, dict[Locale, str]]] = {
    "ios": {Locale.RU: "iOS", Locale.EN: "iOS"},
    "android": {Locale.RU: "Android", Locale.EN: "Android"},
    "windows": {Locale.RU: "Windows", Locale.EN: "Windows"},
    "macos": {Locale.RU: "macOS", Locale.EN: "macOS"},
    "linux": {Locale.RU: "Linux", Locale.EN: "Linux"},
    "androidtv": {Locale.RU: "Android TV", Locale.EN: "Android TV"},
    "appletv": {Locale.RU: "Apple TV", Locale.EN: "Apple TV"},
}

_PLATFORM_BY_PANEL_KEY: Final[dict[str, PlatformId]] = {
    key: platform for platform, key in PANEL_PLATFORM_KEYS.items()
}
_ICON_BY_KEY: Final[dict[str, StepIcon]] = {key: icon for icon, key in STEP_ICON_KEYS.items()}
_STEP_ICON_COLOR: Final[str] = "cyan"
_LINE_MAX: Final[int] = 120
_PARAGRAPH_MAX: Final[int] = 1000
_APP_ID_MAX: Final[int] = 40
_ADDRESS_MAX: Final[int] = 2000
_MAX_BUTTONS: Final[int] = 4
_MAX_STEPS: Final[int] = 10
_MAX_APPS: Final[int] = 12
_TEMPLATE: Final[re.Pattern[str]] = re.compile(r"\{\{[^}]*\}\}")
_NOT_SLUG: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9]+")


def _fill(ours: dict[Any, str], locales: list[str]) -> dict[str, str]:
    fallback = ours.get("en") or next(iter(ours.values()))
    return {code: ours.get(code) or fallback for code in locales}


def _button(
    button: Union[ExternalButton, DeepLinkButton, CopyLinkButton], locales: list[str]
) -> dict[str, Any]:
    if button.kind == "external":
        panel_type, link = "external", button.url
    elif button.kind == "deep_link":
        panel_type, link = "subscriptionLink", button.template
    else:
        panel_type, link = "copyButton", SUBSCRIPTION_LINK_TOKEN
    return {
        "type": panel_type,
        "link": link,
        "text": _fill(button.label, locales),
        "svgIconKey": BUTTON_ICON_KEYS[button.kind],
    }


def _block(step: ConnectStep, locales: list[str]) -> dict[str, Any]:
    title = _fill(step.title, locales)
    return {
        "svgIconKey": STEP_ICON_KEYS[step.icon],
        "svgIconColor": _STEP_ICON_COLOR,
        "title": title,
        # the panel requires a description
        "description": _fill(step.body, locales) if step.body else dict(title),
        "buttons": [_button(button, locales) for button in step.buttons],
    }


def to_panel_config(config: dict[str, Any], catalog: ConnectCatalog) -> dict[str, Any]:
    result = copy.deepcopy(config)
    locales: list[str] = result["locales"]
    old_platforms: dict[str, Any] = result.get("platforms") or {}
    platforms: dict[str, Any] = {}
    for platform in catalog.platforms:
        key = PANEL_PLATFORM_KEYS[platform.id]
        existing = old_platforms.get(key) or {}
        platforms[key] = {
            "displayName": existing.get("displayName")
            or _fill(PLATFORM_NAMES[platform.id], locales),
            "svgIconKey": existing.get("svgIconKey") or PLATFORM_ICON_KEYS[platform.id],
            "apps": [
                {
                    "name": app.name,
                    "featured": app.featured,
                    "blocks": [_block(step, locales) for step in app.steps],
                }
                for app in platform.apps
            ],
        }
    result["platforms"] = platforms
    result["svgLibrary"] = {**(result.get("svgLibrary") or {}), **PANEL_SVG_LIBRARY}
    return result


def platforms_hash(config: dict[str, Any]) -> str:
    payload = json.dumps(
        config.get("platforms") or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _text(value: Any, limit: int) -> dict[Locale, str]:
    if not isinstance(value, dict):
        return {}
    known = {member.value: member for member in Locale}
    out: dict[Locale, str] = {}
    for code, text in value.items():
        if code in known and isinstance(text, str) and text.strip():
            out[known[code]] = text.strip()[:limit]
    return out


def _slug(name: str, taken: set[str]) -> str:
    base = _NOT_SLUG.sub("-", name.lower()).strip("-")[:_APP_ID_MAX] or "app"
    slug, n = base, 1
    while slug in taken:
        n += 1
        suffix = f"-{n}"
        slug = base[: _APP_ID_MAX - len(suffix)].rstrip("-") + suffix
    taken.add(slug)
    return slug


def _foreign_template(link: str) -> bool:
    return any(t != SUBSCRIPTION_LINK_TOKEN for t in _TEMPLATE.findall(link))


def _too_long(kind: Any, link: str) -> bool:
    return kind in ("external", "subscriptionLink") and len(link.strip()) > _ADDRESS_MAX


def _import_button(
    raw: Any, path: str, skipped: list[SkippedItemDto]
) -> Optional[Union[ExternalButton, DeepLinkButton, CopyLinkButton]]:
    def skip(reason: ImportSkipReason) -> None:
        skipped.append(SkippedItemDto(path=path, reason=reason))

    label = _text(raw.get("text"), _LINE_MAX)
    link = raw.get("link")
    if not label:
        skip(ImportSkipReason.EMPTY_TEXT)
        return None
    if not isinstance(link, str):
        skip(ImportSkipReason.UNSUPPORTED_TEMPLATE)
        return None
    kind = raw.get("type")
    if _too_long(kind, link):
        skip(ImportSkipReason.OVER_LIMIT)
        return None
    try:
        if kind == "external":
            return ExternalButton(kind="external", label=label, url=link)
        if kind == "subscriptionLink":
            if _foreign_template(link):
                skip(ImportSkipReason.UNSUPPORTED_TEMPLATE)
                return None
            return DeepLinkButton(kind="deep_link", label=label, template=link)
        if kind == "copyButton":
            if link != SUBSCRIPTION_LINK_TOKEN:
                skip(ImportSkipReason.UNSUPPORTED_TEMPLATE)
                return None
            return CopyLinkButton(kind="copy_link", label=label)
    except ValidationError:
        skip(
            ImportSkipReason.NOT_HTTPS if kind == "external" else ImportSkipReason.FORBIDDEN_SCHEME
        )
        return None
    skip(ImportSkipReason.UNSUPPORTED_TEMPLATE)
    return None


def _import_step(block: Any, path: str, skipped: list[SkippedItemDto]) -> Optional[ConnectStep]:
    title = _text(block.get("title"), _LINE_MAX)
    if not title:
        skipped.append(SkippedItemDto(path=path, reason=ImportSkipReason.EMPTY_TEXT))
        return None
    description = _text(block.get("description"), _PARAGRAPH_MAX)
    buttons: list[Union[ExternalButton, DeepLinkButton, CopyLinkButton]] = []
    for i, raw in enumerate(block.get("buttons") or [], 1):
        button_path = f"{path} / кнопка {i}"
        if len(buttons) >= _MAX_BUTTONS:
            skipped.append(SkippedItemDto(path=button_path, reason=ImportSkipReason.OVER_LIMIT))
            continue
        button = _import_button(raw, button_path, skipped)
        if button is not None:
            buttons.append(button)
    return ConnectStep(
        title=title,
        body=description if description and description != title else None,
        icon=_ICON_BY_KEY.get(block.get("svgIconKey"), "info"),
        buttons=buttons,
    )


def _import_app(
    raw: Any, platform_id: PlatformId, taken: set[str], skipped: list[SkippedItemDto]
) -> Optional[ConnectApp]:
    name = str(raw.get("name") or "").strip()[:_APP_ID_MAX]
    path = f"{platform_id} / {name}"
    steps: list[ConnectStep] = []
    for i, block in enumerate(raw.get("blocks") or [], 1):
        step_path = f"{path} / шаг {i}"
        if len(steps) >= _MAX_STEPS:
            skipped.append(SkippedItemDto(path=step_path, reason=ImportSkipReason.OVER_LIMIT))
            continue
        step = _import_step(block, step_path, skipped)
        if step is not None:
            steps.append(step)
    if not name or not steps:
        skipped.append(SkippedItemDto(path=path, reason=ImportSkipReason.EMPTY_APP))
        return None
    return ConnectApp(
        id=_slug(name, taken), name=name, featured=bool(raw.get("featured")), steps=steps
    )


def from_panel_config(config: dict[str, Any]) -> ImportedCatalogDto:
    skipped: list[SkippedItemDto] = []
    platforms: list[ConnectPlatform] = []
    for key, raw in (config.get("platforms") or {}).items():
        platform_id = _PLATFORM_BY_PANEL_KEY.get(key)
        if platform_id is None:
            continue
        taken: set[str] = set()
        apps: list[ConnectApp] = []
        for i, raw_app in enumerate(raw.get("apps") or []):
            if len(apps) >= _MAX_APPS:
                skipped.append(
                    SkippedItemDto(
                        path=f"{platform_id} / {raw_app.get('name', i + 1)}",
                        reason=ImportSkipReason.OVER_LIMIT,
                    )
                )
                continue
            app = _import_app(raw_app, platform_id, taken, skipped)
            if app is None:
                continue
            if app.featured and any(a.featured for a in apps):
                app = app.model_copy(update={"featured": False})
            apps.append(app)
        if apps:
            platforms.append(ConnectPlatform(id=platform_id, apps=apps))
    return ImportedCatalogDto(catalog=ConnectCatalog(platforms=platforms), skipped=skipped)
