from decimal import Decimal

import pytest

from app.core.db.uow import UnitOfWork
from app.core.enums import Locale, PaymentGatewayType, Role
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.security.permissions import TOKEN_GRANTABLE_PERMISSIONS, Permission
from app.modules.gateways.dto import SetGatewayMinAmountDto, UpdateGatewaySettingsDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.repository import GatewayRepository
from app.modules.gateways.usecases import (
    ClearGatewayMinAmountUseCase,
    SetGatewayMinAmountUseCase,
    UpdateGatewaySettingsUseCase,
)
from app.modules.pricing import PricingRepository
from app.modules.transactions.gateways.registry import RegistryGatewayCurrencies
from app.modules.users.dto import UserDto
from tests.fakes.events import RecordingEventPublisher

OWNER = UserDto(login="admin", name="admin", role=Role.OWNER, language=Locale.EN)
GATEWAY = PaymentGatewayType.RIOPAY


def _set(repo: GatewayRepository, uow: UnitOfWork, publisher: RecordingEventPublisher):
    return SetGatewayMinAmountUseCase(
        repo,
        publisher,  # type: ignore[arg-type]
        uow,
        RegistryGatewayCurrencies(),
        PricingRepository(repo.session),
    )


async def test_set_and_clear_audited_only_on_change(
    gateway_repository: GatewayRepository, uow: UnitOfWork
) -> None:
    publisher = RecordingEventPublisher()
    set_use_case = _set(gateway_repository, uow, publisher)
    clear_use_case = ClearGatewayMinAmountUseCase(gateway_repository, publisher, uow)  # type: ignore[arg-type]
    dto = SetGatewayMinAmountDto(gateway_type=GATEWAY, min_amount=Decimal("100"))

    gateway = await set_use_case(OWNER, dto)
    await set_use_case(OWNER, dto)
    assert gateway.min_amount == Decimal("100.00")
    (event,) = publisher.events
    assert isinstance(event, GatewayChangedEvent)
    assert (event.action, event.min_amount, event.previous_min_amount) == (
        "min_amount",
        "100.00",
        None,
    )

    await set_use_case(
        OWNER, SetGatewayMinAmountDto(gateway_type=GATEWAY, min_amount=Decimal("150"))
    )
    raised = publisher.events[-1]
    assert isinstance(raised, GatewayChangedEvent)
    assert (raised.min_amount, raised.previous_min_amount) == ("150.00", "100.00")

    assert (await clear_use_case(OWNER, GATEWAY)).min_amount is None
    await clear_use_case(OWNER, GATEWAY)
    assert len(publisher.events) == 3
    cleared = publisher.events[-1]
    assert isinstance(cleared, GatewayChangedEvent)
    assert (cleared.min_amount, cleared.previous_min_amount) == (None, "150.00")


@pytest.mark.parametrize("amount", ["0", "-1", "1.005"])
async def test_rejects_invalid_amount(
    gateway_repository: GatewayRepository, uow: UnitOfWork, amount: str
) -> None:
    use_case = _set(gateway_repository, uow, RecordingEventPublisher())
    with pytest.raises(ValidationError) as exc:
        await use_case(
            OWNER, SetGatewayMinAmountDto(gateway_type=GATEWAY, min_amount=Decimal(amount))
        )
    assert exc.value.code is ErrorCode.GATEWAY_MIN_AMOUNT_INVALID


def test_permissions_not_token_grantable() -> None:
    assert Permission.GATEWAYS_MIN_AMOUNT_SET not in TOKEN_GRANTABLE_PERMISSIONS
    assert Permission.GATEWAYS_MIN_AMOUNT_CLEAR not in TOKEN_GRANTABLE_PERMISSIONS


async def test_rejects_fractions_in_a_whole_unit_currency(
    gateway_repository: GatewayRepository, uow: UnitOfWork
) -> None:
    use_case = _set(gateway_repository, uow, RecordingEventPublisher())
    with pytest.raises(ValidationError) as exc:
        # RUB is priced in whole rubles: 10.50 would be charged as 11
        await use_case(
            OWNER, SetGatewayMinAmountDto(gateway_type=GATEWAY, min_amount=Decimal("10.50"))
        )
    assert exc.value.code is ErrorCode.GATEWAY_MIN_AMOUNT_INVALID

    usd = await use_case(
        OWNER,
        SetGatewayMinAmountDto(
            gateway_type=PaymentGatewayType.CRYPTOMUS, min_amount=Decimal("10.50")
        ),
    )
    assert usd.min_amount == Decimal("10.50")


@pytest.mark.parametrize(("currency", "kept"), [("USD", False), ("RUB", True)])
async def test_currency_change_clears_the_minimum(
    gateway_repository: GatewayRepository, uow: UnitOfWork, currency: str, kept: bool
) -> None:
    publisher = RecordingEventPublisher()
    await _set(gateway_repository, uow, publisher)(
        OWNER, SetGatewayMinAmountDto(gateway_type=GATEWAY, min_amount=Decimal("100"))
    )
    update = UpdateGatewaySettingsUseCase(
        gateway_repository,
        publisher,  # type: ignore[arg-type]
        uow,
        RegistryGatewayCurrencies(),
    )

    gateway = await update(
        OWNER, UpdateGatewaySettingsDto(type=GATEWAY, values={"currency": currency})
    )

    assert (gateway.min_amount is not None) is kept
    async with uow:
        stored = await gateway_repository.find_min_amount(GATEWAY)
    assert (stored is not None) is kept
    cleared = [
        event
        for event in publisher.events[1:]
        if isinstance(event, GatewayChangedEvent) and event.action == "min_amount"
    ]
    if kept:
        assert not cleared
    else:
        (event,) = cleared
        assert (event.min_amount, event.previous_min_amount) == (None, "100.00")
