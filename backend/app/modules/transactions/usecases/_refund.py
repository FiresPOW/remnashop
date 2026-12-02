from typing import Final, Optional

from app.core.enums import PaymentGatewayType, PurchaseType, TransactionStatus
from app.modules.subscriptions import PurchaseRollbackDto
from app.modules.transactions.dto import RefundRefusal, TransactionDto
from app.modules.transactions.repository import TransactionRepository
from app.modules.users import UserDto

_REFUNDABLE_GATEWAYS: Final[frozenset[PaymentGatewayType]] = frozenset(
    {PaymentGatewayType.TELEGRAM_STARS, PaymentGatewayType.YOOKASSA}
)


def refund_refusal(
    order: TransactionDto, payer: Optional[UserDto], bot_configured: bool
) -> Optional[RefundRefusal]:
    if order.status is not TransactionStatus.PAID:
        return RefundRefusal.NOT_PAID
    if order.gateway_type not in _REFUNDABLE_GATEWAYS:
        return RefundRefusal.GATEWAY_NOT_SUPPORTED
    if order.is_test:
        return RefundRefusal.TEST_ORDER
    if not order.external_payment_id:
        return RefundRefusal.NO_CHARGE_ID
    if payer is None:
        return RefundRefusal.NO_PAYER
    if order.gateway_type is not PaymentGatewayType.TELEGRAM_STARS:
        return None
    if payer.telegram_id is None:
        return RefundRefusal.NO_TELEGRAM_ID
    if not bot_configured:
        return RefundRefusal.BOT_NOT_CONFIGURED
    return None


async def rollback_input(
    transaction_repository: TransactionRepository, order: TransactionDto
) -> PurchaseRollbackDto:
    has_later_paid_order = False
    if (
        order.fulfilled_subscription_id is not None
        and order.created_at is not None
        and order.purchase_type in (PurchaseType.NEW, PurchaseType.CHANGE)
    ):
        has_later_paid_order = await transaction_repository.has_later_paid_order(
            order.fulfilled_subscription_id, order.created_at
        )
    return PurchaseRollbackDto(
        purchase_type=order.purchase_type,
        target_subscription_id=order.target_subscription_id,
        fulfilled_subscription_id=order.fulfilled_subscription_id,
        duration_days=order.duration_days,
        price_paid=order.final_price,
        currency=order.currency,
        has_later_paid_order=has_later_paid_order,
        idempotency_key=order.idempotency_key,
        added_days=order.added_days,
    )
