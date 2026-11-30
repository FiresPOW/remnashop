from app.core.db.uow import UnitOfWork
from app.core.enums import LegalDocumentKind, Locale, PurchaseChannel
from app.modules.legal.document_texts import LegalDocumentTexts
from app.modules.legal.dto import CreateLegalRevisionDto
from app.modules.legal.repository import LegalRepository
from app.modules.translations import TranslationRepository

KIND = LegalDocumentKind.RECURRING_TERMS


async def _publish(repo: LegalRepository, locale: Locale, body: str, *, shown: bool) -> None:
    await repo.add_revision(
        CreateLegalRevisionDto(
            kind=KIND, locale=locale, channel=None, title="t", body=body, created_by=None
        )
    )
    await repo.update_document(KIND, show_in_bot=shown, show_in_cabinet=shown)


async def test_no_text_while_the_shop_has_published_none(
    legal_repository: LegalRepository,
    translation_repository: TranslationRepository,
    uow: UnitOfWork,
) -> None:
    texts = LegalDocumentTexts(legal_repository, translation_repository, uow)
    assert await texts.body(KIND, PurchaseChannel.BOT, Locale.RU) is None


async def test_the_shops_published_text_is_used(
    legal_repository: LegalRepository,
    translation_repository: TranslationRepository,
    uow: UnitOfWork,
) -> None:
    default = await translation_repository.get_default_locale()
    await _publish(legal_repository, default, "  ## Our rules\n", shown=True)
    texts = LegalDocumentTexts(legal_repository, translation_repository, uow)
    assert await texts.body(KIND, PurchaseChannel.CABINET, default) == "## Our rules"


async def test_a_hidden_document_is_not_used(
    legal_repository: LegalRepository,
    translation_repository: TranslationRepository,
    uow: UnitOfWork,
) -> None:
    default = await translation_repository.get_default_locale()
    await _publish(legal_repository, default, "## Draft", shown=False)
    texts = LegalDocumentTexts(legal_repository, translation_repository, uow)
    assert await texts.body(KIND, PurchaseChannel.BOT, default) is None
