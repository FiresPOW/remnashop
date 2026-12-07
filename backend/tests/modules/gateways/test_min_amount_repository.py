from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.enums import PaymentGatewayType
from app.modules.gateways.repository import GatewayRepository


async def test_min_amount_round_trip(gateway_repository: GatewayRepository) -> None:
    gateway = PaymentGatewayType.RIOPAY
    assert await gateway_repository.find_min_amount(gateway) is None

    dto = await gateway_repository.set_min_amount(gateway, Decimal("100"))

    assert dto.min_amount == Decimal("100.00")
    assert await gateway_repository.find_min_amount(gateway) == Decimal("100.00")

    await gateway_repository.set_min_amount(gateway, None)
    assert await gateway_repository.find_min_amount(gateway) is None


async def test_min_amount_must_be_positive(gateway_repository: GatewayRepository) -> None:
    with pytest.raises(IntegrityError):
        await gateway_repository.set_min_amount(PaymentGatewayType.RIOPAY, Decimal(0))
