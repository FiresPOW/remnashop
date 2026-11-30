import hashlib
import hmac
import json
from decimal import Decimal
from typing import Any

import pytest

from app.core.enums import Currency, TransactionStatus
from app.core.exceptions import PaymentGatewayError
from app.modules.transactions.gateways.base import PaymentHttpClient, WebhookSignal
from app.modules.transactions.gateways.recrypto import ReCryptoGateway
from tests.modules.transactions.gateways.support import (
    NO_HTTP,
    ORDER_REF,
    PAYMENT_TEXT,
    RETURN_URL,
    WEBHOOK_URL,
    HttpRecorder,
    json_response,
    make_order,
    webhook,
)

_SETTINGS = {"api_key": "rc_api_key", "callback_secret": "rc_callback_secret"}
_INVOICE_ID = "cmo6bst560003mm01kbx21and"
_SIGNAL = WebhookSignal(reference=ORDER_REF, claims_paid=True, provider_payment_id=_INVOICE_ID)


def _gateway(*, http: PaymentHttpClient = NO_HTTP) -> ReCryptoGateway:
    return ReCryptoGateway(
        settings=_SETTINGS, webhook_url=WEBHOOK_URL, return_url=RETURN_URL, http=http
    )


def _signed(body: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(body, separators=(",", ":")).encode()
    signature = hmac.new(b"rc_callback_secret", raw, hashlib.sha256).hexdigest()
    return raw, {"X-Signature": signature}


def _event(event_type: str, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "invoice_id": _INVOICE_ID,
        "merchant_order_id": ORDER_REF,
        "status": event_type.removeprefix("invoice."),
        "event_type": event_type,
    }
    body.update(overrides)
    return body


def _invoice(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": _INVOICE_ID,
        "merchantOrderId": ORDER_REF,
        "status": "paid",
        "fiatAmount": 5.5,
        "fiatCurrency": "USD",
        "amountReceivedUsd": "5.50",
    }
    data.update(overrides)
    return {"data": data}


async def test_create_payment_signs_the_exact_body_sent() -> None:
    http = HttpRecorder(
        json_response({"data": {"invoiceId": _INVOICE_ID, "paymentUrl": "https://pay.rc/1"}})
    )
    order = make_order(currency=Currency.USD, final_price=Decimal("5.50"))

    intent = await _gateway(http=http.client).create_payment(order, PAYMENT_TEXT)

    sent = http.last.content
    payload = json.loads(sent)
    assert http.last.url.path == "/api/v1/invoices"
    assert http.last.headers["X-API-Key"] == "rc_api_key"
    expected = hmac.new(b"rc_callback_secret", sent, hashlib.sha256).hexdigest()
    assert http.last.headers["X-Signature"] == expected
    assert payload["amount"] == 5.5
    assert payload["currency"] == "USD"
    assert payload["orderId"] == ORDER_REF
    assert payload["successUrl"] == RETURN_URL
    assert "network" not in payload
    assert intent.provider_payment_id == _INVOICE_ID
    assert intent.confirmation_url == "https://pay.rc/1"


async def test_create_payment_rejects_a_response_without_a_checkout_url() -> None:
    http = HttpRecorder(json_response({"data": {"invoiceId": _INVOICE_ID}}))
    with pytest.raises(PaymentGatewayError):
        await _gateway(http=http.client).create_payment(make_order(), PAYMENT_TEXT)


async def test_parse_webhook_checks_the_callback_secret() -> None:
    raw, headers = _signed(_event("invoice.paid"))

    signal = await _gateway().parse_webhook(webhook(raw, headers))

    assert signal is not None and signal.claims_paid is True
    assert signal.reference == ORDER_REF
    assert signal.provider_payment_id == _INVOICE_ID

    with pytest.raises(PaymentGatewayError):
        await _gateway().parse_webhook(webhook(raw, {"X-Signature": "0" * 64}))
    with pytest.raises(PaymentGatewayError):
        await _gateway().parse_webhook(webhook(raw))


async def test_parse_webhook_does_not_accept_the_api_key_as_the_signing_key() -> None:
    raw = json.dumps(_event("invoice.paid")).encode()
    signed_with_api_key = hmac.new(b"rc_api_key", raw, hashlib.sha256).hexdigest()
    with pytest.raises(PaymentGatewayError):
        await _gateway().parse_webhook(webhook(raw, {"X-Signature": signed_with_api_key}))


async def test_parse_webhook_reports_a_cancelled_invoice() -> None:
    raw, headers = _signed(_event("invoice.cancelled"))

    signal = await _gateway().parse_webhook(webhook(raw, headers))

    assert signal is not None and signal.claims_paid is False
    assert signal.reported_status is TransactionStatus.CANCELED


@pytest.mark.parametrize(
    "event_type",
    [
        "invoice.expired",
        "invoice.late_payment",
        "invoice.seen_onchain",
        "invoice.confirming",
        "invoice.underpaid",
        "invoice.overpaid",
        "invoice.failed",
        "invoice.payment_adjusted",
    ],
)
async def test_parse_webhook_ignores_events_that_do_not_settle_an_order(event_type: str) -> None:
    raw, headers = _signed(_event(event_type))
    assert await _gateway().parse_webhook(webhook(raw, headers)) is None


async def test_fetch_payment_reads_the_invoice_by_id() -> None:
    http = HttpRecorder(json_response(_invoice()))

    payment = await _gateway(http=http.client).fetch_payment(make_order(), _SIGNAL)

    assert http.last.url.path == f"/api/v1/invoices/{_INVOICE_ID}"
    assert http.last.headers["X-API-Key"] == "rc_api_key"
    assert "X-Signature" not in http.last.headers
    assert payment.paid is True
    assert payment.amount == Decimal("5.50")
    assert payment.currency == "USD"
    assert payment.reference == ORDER_REF


@pytest.mark.parametrize("status", ["paid", "settlement_pending", "settled"])
async def test_fetch_payment_counts_settled_statuses_as_paid(status: str) -> None:
    http = HttpRecorder(json_response(_invoice(status=status)))
    payment = await _gateway(http=http.client).fetch_payment(make_order(), _SIGNAL)
    assert payment.paid is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": "waiting_payment"},
        {"status": "expired"},
        {"amountReceivedUsd": None},
        {"fiatCurrency": None},
    ],
)
async def test_fetch_payment_does_not_claim_an_unpaid_or_unpriced_invoice(
    overrides: dict[str, Any],
) -> None:
    http = HttpRecorder(json_response(_invoice(**overrides)))
    payment = await _gateway(http=http.client).fetch_payment(make_order(), _SIGNAL)
    assert payment.paid is False


async def test_confirm_credits_a_full_payment() -> None:
    order = make_order(currency=Currency.USD, final_price=Decimal("5.50"))
    http = HttpRecorder(json_response(_invoice()))

    assert await _gateway(http=http.client).confirm(order, _SIGNAL) is not None


async def test_confirm_rejects_an_underpaid_invoice_accepted_by_hand() -> None:
    # the provider reports "paid" with the received amount below the order price
    order = make_order(currency=Currency.USD, final_price=Decimal("5.50"))
    http = HttpRecorder(json_response(_invoice(amountReceivedUsd="5.00")))

    assert await _gateway(http=http.client).confirm(order, _SIGNAL) is None


async def test_confirm_rejects_a_different_currency() -> None:
    order = make_order(currency=Currency.USD, final_price=Decimal("5.50"))
    http = HttpRecorder(json_response(_invoice(fiatCurrency="RUB")))

    assert await _gateway(http=http.client).confirm(order, _SIGNAL) is None
