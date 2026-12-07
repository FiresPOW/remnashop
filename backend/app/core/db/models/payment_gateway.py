from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, Index, Numeric, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import BaseSql
from app.core.db.encrypted_string import EncryptedString
from app.core.db.timestamp import TimestampMixin
from app.core.enums import PaymentGatewayType, PaymentMethodKind


class PaymentGateway(BaseSql, TimestampMixin):
    __tablename__ = "payment_gateways"
    # one recommended payment method per shop
    __table_args__ = (
        CheckConstraint("min_amount > 0", name="min_amount_positive"),
        Index(
            "ux_payment_gateways_recommended",
            "is_recommended",
            unique=True,
            postgresql_where=text("is_recommended"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[PaymentGatewayType] = mapped_column(unique=True)
    order_index: Mapped[int] = mapped_column(default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(default=False, server_default="false")
    # bot and Mini App; Telegram's rules allow only Stars there for digital goods
    telegram_enabled: Mapped[bool] = mapped_column(default=False, server_default="false")
    cabinet_enabled: Mapped[bool] = mapped_column(default=True, server_default="true")
    is_recommended: Mapped[bool] = mapped_column(default=False, server_default="false")
    # YooKassa's row of that method; NULL: its full payment page, or a gateway with one row
    recommended_method: Mapped[Optional[PaymentMethodKind]]

    # smallest order the gateway accepts, in the gateway's currency; NULL: no minimum
    min_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))

    # JSON dict[str, str] encrypted as one blob: the field set differs per type
    # (modules/gateways/field_catalog.py) and the admin form saves it whole
    settings: Mapped[Optional[str]] = mapped_column(EncryptedString())
