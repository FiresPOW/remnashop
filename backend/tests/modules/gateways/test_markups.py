from app.core.enums import PaymentGatewayType, PaymentMethodKind
from app.modules.gateways.gateway_settings import markup_method


def test_markup_method_key() -> None:
    sbp = PaymentMethodKind.SBP
    assert markup_method(PaymentGatewayType.YOOKASSA, sbp) is sbp
    assert markup_method(PaymentGatewayType.YOOKASSA, None) is None
    # a method sent for a gateway without methods doesn't pick a row of its own
    assert markup_method(PaymentGatewayType.PLATEGA, sbp) is None
