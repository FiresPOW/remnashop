from app.modules.legal.di import get_legal_providers
from app.modules.legal.document_texts import LegalDocumentTexts
from app.modules.legal.dto import (
    AcceptLegalDocumentsDto,
    GetPendingLegalDocumentsDto,
    LegalRevisionDto,
    PendingLegalDocumentsDto,
)
from app.modules.legal.recorder import LegalAcceptanceRecorder
from app.modules.legal.usecases import (
    AcceptLegalDocumentsUseCase,
    GetPendingLegalDocumentsUseCase,
    ListVisibleLegalDocumentsUseCase,
)

__all__ = [
    "AcceptLegalDocumentsDto",
    "AcceptLegalDocumentsUseCase",
    "GetPendingLegalDocumentsDto",
    "GetPendingLegalDocumentsUseCase",
    "LegalAcceptanceRecorder",
    "LegalDocumentTexts",
    "LegalRevisionDto",
    "ListVisibleLegalDocumentsUseCase",
    "PendingLegalDocumentsDto",
    "get_legal_providers",
]
