from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from app.core.enums import Currency, PurchaseType
from app.modules.transactions.dto import TransactionDto
from app.modules.transactions.fulfillment import dispatch_fulfillment
from tests.modules.subscriptions.factories import make_plan_snapshot


class _Dispatch:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def kiq(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)


async def test_fulfilment_carries_the_credit_fixed_at_checkout() -> None:
    dispatch = _Dispatch()
    order = SimpleNamespace(
        user_id=1,
        plan_snapshot=SimpleNamespace(to_json=lambda: {}),
        duration_days=0,
        final_price=Decimal("500.00"),
        plan_paid=Decimal("500.00"),
        base_price=Decimal("3000.00"),
        change_credit=Decimal("2500.00"),
        currency=Currency.RUB,
        purchase_type=PurchaseType.CHANGE,
        target_subscription_id=7,
        idempotency_key="order-key",
        fulfillment_approved=False,
    )

    await dispatch_fulfillment(dispatch, order)  # type: ignore[arg-type]

    assert dispatch.calls[0]["change_credit"] == "2500.00"


def _marked_up_order(markup: str) -> TransactionDto:
    return TransactionDto.model_construct(
        user_id=1,
        plan_snapshot=make_plan_snapshot(price_paid=Decimal("199")),
        duration_days=30,
        final_price=Decimal("205.97") if markup != "0" else Decimal("199"),
        base_price=Decimal("199"),
        change_credit=Decimal(0),
        method_markup_percent=Decimal(markup),
        currency=Currency.RUB,
        purchase_type=PurchaseType.NEW,
        target_subscription_id=None,
        idempotency_key="order-key",
        fulfillment_approved=False,
    )


async def test_fulfilment_records_the_plan_paid_without_the_method_markup() -> None:
    # the term's paid feeds the plan-change credit: the gateway's fee is not the plan's
    dispatch = _Dispatch()

    await dispatch_fulfillment(dispatch, _marked_up_order("3.5"))  # type: ignore[arg-type]

    assert dispatch.calls[0]["price_paid"] == "199"


def test_plan_paid_is_the_order_total_without_a_method_markup() -> None:
    order = _marked_up_order("0").model_copy(update={"final_price": Decimal("150")})

    assert order.plan_paid == Decimal("150")
