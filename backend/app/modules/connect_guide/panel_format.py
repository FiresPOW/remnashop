"""The shop's connect guide catalog <-> a Remnawave subscription-page config.

Pure conversion; fetching and patching the config is the caller's job.
"""

import copy
import hashlib
import json
import re
from functools import partial
from typing import Any, Final, Optional, Union

from pydantic import ValidationError

from app.core.enums import Locale
from app.modules.connect_guide.catalog import (
    ADDRESS_MAX_LENGTH,
    APP_NAME_MAX_LENGTH,
    LINE_MAX_LENGTH,
    MAX_APPS,
    MAX_BUTTONS,
    MAX_STEPS,
    PARAGRAPH_MAX_LENGTH,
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
from app.modules.connect_guide.dto import (
    ImportedCatalogDto,
    ImportSkipReason,
    PanelBrandingDto,
    SkippedItemDto,
)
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


def to_panel_config(
    config: dict[str, Any],
    catalog: ConnectCatalog,
    branding: Optional[PanelBrandingDto] = None,
) -> dict[str, Any]:
    result = copy.deepcopy(config)
    if branding is not None:
        settings = result.setdefault("brandingSettings", {})
        for key, value in (
            ("title", branding.title),
            ("logoUrl", branding.logo_url),
            ("supportUrl", branding.support_url),
        ):
            if value:
                settings[key] = value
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
    base = _NOT_SLUG.sub("-", name.lower()).strip("-")[:APP_NAME_MAX_LENGTH] or "app"
    slug, n = base, 1
    while slug in taken:
        n += 1
        suffix = f"-{n}"
        slug = base[: APP_NAME_MAX_LENGTH - len(suffix)].rstrip("-") + suffix
    taken.add(slug)
    return slug


def _refusal(kind: Any, link: Any) -> Optional[ImportSkipReason]:
    if not isinstance(link, str):
        return ImportSkipReason.UNSUPPORTED_TEMPLATE
    if kind in ("external", "subscriptionLink") and len(link.strip()) > ADDRESS_MAX_LENGTH:
        return ImportSkipReason.OVER_LIMIT
    if kind == "copyButton" and link != SUBSCRIPTION_LINK_TOKEN:
        return ImportSkipReason.UNSUPPORTED_TEMPLATE
    if kind == "subscriptionLink" and any(
        t != SUBSCRIPTION_LINK_TOKEN for t in _TEMPLATE.findall(link)
    ):
        return ImportSkipReason.UNSUPPORTED_TEMPLATE
    return None


def _import_button(
    raw: Any, at: partial[SkippedItemDto], skipped: list[SkippedItemDto]
) -> Optional[Union[ExternalButton, DeepLinkButton, CopyLinkButton]]:
    label = _text(raw.get("text"), LINE_MAX_LENGTH)
    link, kind = raw.get("link"), raw.get("type")
    reason = ImportSkipReason.EMPTY_TEXT if not label else _refusal(kind, link)
    if reason is None:
        try:
            if kind == "external":
                return ExternalButton(kind="external", label=label, url=link)
            if kind == "subscriptionLink":
                return DeepLinkButton(kind="deep_link", label=label, template=link)
            if kind == "copyButton":
                return CopyLinkButton(kind="copy_link", label=label)
            reason = ImportSkipReason.UNSUPPORTED_TEMPLATE
        except ValidationError:
            reason = (
                ImportSkipReason.NOT_HTTPS
                if kind == "external"
                else ImportSkipReason.FORBIDDEN_SCHEME
            )
    skipped.append(at(reason=reason))
    return None


def _import_step(
    block: Any, at: partial[SkippedItemDto], skipped: list[SkippedItemDto]
) -> Optional[ConnectStep]:
    title = _text(block.get("title"), LINE_MAX_LENGTH)
    if not title:
        skipped.append(at(reason=ImportSkipReason.EMPTY_TEXT))
        return None
    description = _text(block.get("description"), PARAGRAPH_MAX_LENGTH)
    buttons: list[Union[ExternalButton, DeepLinkButton, CopyLinkButton]] = []
    for i, raw in enumerate(block.get("buttons") or [], 1):
        button_at = partial(at, button=i)
        if len(buttons) >= MAX_BUTTONS:
            skipped.append(button_at(reason=ImportSkipReason.OVER_LIMIT))
            continue
        button = _import_button(raw, button_at, skipped)
        if button is not None:
            buttons.append(button)
    return ConnectStep(
        title=title,
        body=description if description and description != title else None,
        icon=_ICON_BY_KEY.get(block.get("svgIconKey"), "info"),
        buttons=buttons,
    )


def _app_name(raw: Any) -> str:
    return str(raw.get("name") or "").strip()[:APP_NAME_MAX_LENGTH]


def _import_app(
    raw: Any, platform_id: PlatformId, taken: set[str], skipped: list[SkippedItemDto]
) -> Optional[ConnectApp]:
    name = _app_name(raw)
    at = partial(SkippedItemDto, platform=platform_id, app=name or None)
    steps: list[ConnectStep] = []
    for i, block in enumerate(raw.get("blocks") or [], 1):
        step_at = partial(at, step=i)
        if len(steps) >= MAX_STEPS:
            skipped.append(step_at(reason=ImportSkipReason.OVER_LIMIT))
            continue
        step = _import_step(block, step_at, skipped)
        if step is not None:
            steps.append(step)
    if not name or not steps:
        skipped.append(at(reason=ImportSkipReason.EMPTY_APP))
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
        for raw_app in raw.get("apps") or []:
            if len(apps) >= MAX_APPS:
                skipped.append(
                    SkippedItemDto(
                        platform=platform_id,
                        app=_app_name(raw_app) or None,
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
