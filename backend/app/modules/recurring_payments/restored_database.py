from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import PaymentGatewayType
from app.modules.gateways import GatewayRepository, YooKassaPaymentMode, yookassa_payment_mode


async def pause_restored_recurring(session: AsyncSession) -> YooKassaPaymentMode:
    """Returns the mode before: "single" means nothing was paused."""
    # the snapshot's due dates are behind: a debit would charge a period paid again
    gateways = GatewayRepository(session)
    mode = yookassa_payment_mode(await gateways.get_raw_settings(PaymentGatewayType.YOOKASSA))
    if mode != "single":
        await gateways.update_settings(PaymentGatewayType.YOOKASSA, {"payment_mode": "single"})
    return mode
