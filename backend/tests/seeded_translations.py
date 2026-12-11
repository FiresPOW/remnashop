from functools import cache
from pathlib import Path
from typing import Final

from fluentogram import TranslatorHub

from app.core.constants import ASSETS_DIR
from app.core.enums import Locale
from app.modules.translations.dto import TranslationEntryDto
from app.modules.translations.seed import _parse_seed_file
from app.modules.translations.serializer import serialize_to_fluent
from app.telegram.i18n import build_translator_hub

TRANSLATIONS_DIR: Final[Path] = ASSETS_DIR / "translations"


@cache
def seeded_fluent_source(locale: Locale, *files: str) -> str:
    """A locale's .ftl files as the bot reads them in production: seeded into
    rows, then serialized back from the database."""
    paths = [TRANSLATIONS_DIR / locale.value / name for name in files] or sorted(
        (TRANSLATIONS_DIR / locale.value).glob("*.ftl")
    )
    return serialize_to_fluent(
        [
            TranslationEntryDto(
                locale=locale,
                message_id=message_id,
                attribute_id=attribute_id,
                value=value,
                default_value=value,
            )
            for path in paths
            for message_id, attribute_id, value in _parse_seed_file(path)
        ]
    )


@cache
def seeded_hub(locale: Locale, *files: str) -> TranslatorHub:
    """One locale's hub over the seeded texts; compiled once per run, since compiling
    every .ftl file costs ~0.5 s and a hub hands out a fresh runner on each call."""
    return build_translator_hub([locale], {locale: seeded_fluent_source(locale, *files)}, locale)
