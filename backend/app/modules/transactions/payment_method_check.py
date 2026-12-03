from typing import Optional

from app.core.enums import PaymentGatewayType, PaymentMethodKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.modules.gateways import yookassa_payment_methods


def assert_payment_method_offered(
    gateway_type: PaymentGatewayType,
    settings: dict[str, str],
    method: Optional[PaymentMethodKind],
) -> None:
    # no method is the gateway's own page, which a client a version behind still sends
    if method is None:
        return
    if gateway_type is not PaymentGatewayType.YOOKASSA or method not in yookassa_payment_methods(
        settings
    ):
        raise ValidationError(
            f"Payment method '{method.value}' is not available",
            code=ErrorCode.GATEWAY_NOT_AVAILABLE,
        )
