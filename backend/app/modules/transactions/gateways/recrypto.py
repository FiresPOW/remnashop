import time
from typing import Any, Final, Optional

from app.core.enums import Currency, TransactionStatus
from app.core.exceptions import PaymentGatewayError
from app.modules.gateways import ReCryptoSettings
from app.modules.transactions.dto import PaymentTextDto, TransactionDto, WebhookRequest
from app.modules.transactions.gateways.base import (
    PaymentGateway,
    PaymentIntent,
    ProviderPayment,
    WebhookSignal,
)
from app.modules.transactions.gateways.common import (
    PROVIDER_API_TIMEOUT_S,
    compact_json,
    hmac_hex,
    parse_json,
    safe_equals,
    to_decimal,
)

_API_BASE: Final[str] = "https://api.recrypto.me"
_EVENT_PAID: Final[str] = "invoice.paid"
_EVENT_CANCELLED: Final[str] = "invoice.cancelled"
# settlement_pending and settled follow paid
_PAID_STATUSES: Final[frozenset[str]] = frozenset({"paid", "settlement_pending", "settled"})


# Docs: https://app.recrypto.me/docs/api
class ReCryptoGateway(PaymentGateway[ReCryptoSettings]):
    settings_model = ReCryptoSettings
    currency = Currency.USD

    async def create_payment(self, order: TransactionDto, text: PaymentTextDto) -> PaymentIntent:
        # a repeated orderId returns the same invoice
        payload: dict[str, Any] = {
            "amount": float(f"{order.final_price:.2f}"),
            "currency": order.currency.value,
            "orderId": order.idempotency_key,
            "orderDescription": text.localized_description[:1000],
            "successUrl": self._return_url,
            "failUrl": self._return_url,
            "returnUrl": self._return_url,
        }
        # signed bytes are the bytes sent
        raw = compact_json(payload)
        response = await self._http.post(
            f"{_API_BASE}/api/v1/invoices",
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-API-Key": self._api_key(),
                "X-Timestamp": str(int(time.time() * 1000)),
                "X-Signature": hmac_hex(self._callback_secret(), raw),
            },
            timeout=PROVIDER_API_TIMEOUT_S,
        )
        response.raise_for_status()
        data = parse_json(response.content, "ReCrypto").get("data")
        if not isinstance(data, dict):
            raise PaymentGatewayError("ReCrypto response missing 'data'")
        invoice_id = data.get("invoiceId")
        payment_url = data.get("paymentUrl")
        if not invoice_id or not payment_url:
            raise PaymentGatewayError("ReCrypto response missing 'invoiceId'/'paymentUrl'")
        return PaymentIntent(
            confirmation_url=str(payment_url),
            provider_payment_id=str(invoice_id),
        )

    async def parse_webhook(self, request: WebhookRequest) -> Optional[WebhookSignal]:
        signature = request.headers.get("x-signature", "")
        expected = hmac_hex(self._callback_secret(), request.body)
        if not signature or not safe_equals(expected, signature, ignore_case=True):
            raise PaymentGatewayError("Invalid ReCrypto webhook signature")

        data = parse_json(request.body, "ReCrypto")
        reference = data.get("merchant_order_id")
        invoice_id = data.get("invoice_id")
        if not reference or not invoice_id:
            raise PaymentGatewayError("ReCrypto webhook missing 'merchant_order_id'/'invoice_id'")

        event = str(data.get("event_type") or "").lower()
        if event == _EVENT_PAID:
            return WebhookSignal(
                reference=str(reference),
                claims_paid=True,
                provider_payment_id=str(invoice_id),
            )
        if event == _EVENT_CANCELLED:
            return WebhookSignal(
                reference=str(reference),
                claims_paid=False,
                provider_payment_id=str(invoice_id),
                reported_status=TransactionStatus.CANCELED,
            )
        # expired (which can still turn into a late payment), seen_onchain,
        # confirming, underpaid, overpaid, failed, payment_adjusted: nothing to act on
        return None

    async def fetch_payment(self, order: TransactionDto, signal: WebhookSignal) -> ProviderPayment:
        invoice_id = signal.provider_payment_id or order.external_payment_id
        if not invoice_id:
            raise PaymentGatewayError("ReCrypto invoice id is unknown")

        response = await self._http.get(
            f"{_API_BASE}/api/v1/invoices/{invoice_id}",
            headers={"X-API-Key": self._api_key()},
            timeout=PROVIDER_API_TIMEOUT_S,
        )
        response.raise_for_status()
        data = parse_json(response.content, "ReCrypto").get("data")
        if not isinstance(data, dict):
            raise PaymentGatewayError("ReCrypto response missing 'data'")

        # underpaid but accepted by hand arrives as paid; confirm() rejects the short amount
        amount = to_decimal(data.get("amountReceivedUsd"))
        currency = data.get("fiatCurrency")
        return ProviderPayment(
            paid=data.get("status") in _PAID_STATUSES
            and amount is not None
            and isinstance(currency, str),
            amount=amount,
            reference=str(data.get("merchantOrderId") or ""),
            currency=currency if isinstance(currency, str) else None,
            provider_payment_id=str(data.get("id") or invoice_id),
        )

    def _api_key(self) -> str:
        return self.settings.api_key.get_secret_value()

    def _callback_secret(self) -> str:
        return self.settings.callback_secret.get_secret_value()
