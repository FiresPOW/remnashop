from typing import Optional

from app.core.db.uow import UnitOfWork
from app.core.enums import LegalDocumentKind, Locale, PurchaseChannel
from app.modules.legal.repository import LegalRepository
from app.modules.legal.visibility import visible_documents
from app.modules.translations import TranslationRepository


class LegalDocumentTexts:
    """A document's text as a customer reads it; none while unpublished or hidden on the channel."""

    def __init__(
        self,
        legal_repository: LegalRepository,
        translation_repository: TranslationRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repo = legal_repository
        self._translations = translation_repository
        self._uow = uow

    async def body(
        self, kind: LegalDocumentKind, channel: PurchaseChannel, locale: Locale
    ) -> Optional[str]:
        async with self._uow:
            revisions = await visible_documents(
                self._repo,
                await self._repo.list_documents(),
                channel,
                locale,
                await self._translations.get_default_locale(),
                await self._translations.list_active_locales(),
                kinds=frozenset({kind}),
            )
        return revisions[0].body.strip() if revisions else None
