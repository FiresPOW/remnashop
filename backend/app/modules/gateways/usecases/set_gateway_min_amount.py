from loguru import logger

from app.core.actor import Actor
from app.core.constants import ONE_CENT
from app.core.db.uow import UnitOfWork
from app.core.enums import RoundingMode
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.gateways.dto import PaymentGatewayDto, SetGatewayMinAmountDto
from app.modules.gateways.events import GatewayChangedEvent
from app.modules.gateways.ports import GatewayCurrencies
from app.modules.gateways.repository import GatewayRepository
from app.modules.pricing import PricingRepository


class SetGatewayMinAmountUseCase(UseCase[SetGatewayMinAmountDto, PaymentGatewayDto]):
    required_permission = Permission.GATEWAYS_MIN_AMOUNT_SET

    def __init__(
        self,
        gateway_repository: GatewayRepository,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
        currencies: GatewayCurrencies,
        pricing_repository: PricingRepository,
    ) -> None:
        self._gateway_repository = gateway_repository
        self._event_publisher = event_publisher
        self._uow = uow
        self._currencies = currencies
        self._pricing_repository = pricing_repository

    async def _execute(self, actor: Actor, data: SetGatewayMinAmountDto) -> PaymentGatewayDto:
        amount = data.min_amount
        if not amount > 0 or amount != amount.quantize(ONE_CENT):
            raise ValidationError(
                "Minimum amount must be positive with at most two decimals",
                code=ErrorCode.GATEWAY_MIN_AMOUNT_INVALID,
            )
        async with self._uow:
            settings = await self._gateway_repository.get_raw_settings(data.gateway_type)
            currency = self._currencies.currency_of(data.gateway_type, settings)
            rate = (await self._pricing_repository.get_rate_table()).for_currency(currency)
            # checkout would round it up to a whole unit: the dashboard must show what is charged
            if rate.rounding_mode is RoundingMode.INTEGER and amount != amount.to_integral_value():
                raise ValidationError(
                    "Minimum amount must be whole in a currency without fractions",
                    code=ErrorCode.GATEWAY_MIN_AMOUNT_INVALID,
                )
            before = await self._gateway_repository.find_min_amount(data.gateway_type)
            if before == amount:
                return await self._gateway_repository.get_by_type(data.gateway_type)
            gateway = await self._gateway_repository.set_min_amount(data.gateway_type, amount)
            await self._event_publisher.publish(
                GatewayChangedEvent(
                    actor=actor,
                    action="min_amount",
                    gateway_type=data.gateway_type,
                    min_amount=str(gateway.min_amount),
                    previous_min_amount=None if before is None else str(before),
                )
            )
        logger.info(f"{actor.log} Set minimum amount on '{data.gateway_type.value}'")
        return gateway
