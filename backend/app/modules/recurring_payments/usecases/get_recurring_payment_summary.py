from dataclasses import replace

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.enums import PaymentGatewayType
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways import GatewayRepository, yookassa_recurring_enabled
from app.modules.recurring_payments.admin_repository import RecurringPaymentAdminRepository
from app.modules.recurring_payments.dto import RecurringPaymentSummaryDto


class GetRecurringPaymentSummaryUseCase(UseCase[None, RecurringPaymentSummaryDto]):
    required_permission = Permission.TRANSACTIONS_RECURRING_SUMMARY_VIEW

    def __init__(
        self,
        repository: RecurringPaymentAdminRepository,
        gateway_repository: GatewayRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repository = repository
        self._gateway_repository = gateway_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: None) -> RecurringPaymentSummaryDto:
        async with self._uow:
            summary = await self._repository.summary()
            gateway = await self._gateway_repository.get_by_type(PaymentGatewayType.YOOKASSA)
        return replace(summary, is_enabled=yookassa_recurring_enabled(gateway.values))
