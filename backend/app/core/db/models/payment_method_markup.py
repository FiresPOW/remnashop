from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import MAX_MARKUP_PERCENT
from app.core.db.base import BaseSql
from app.core.db.timestamp import TimestampMixin
from app.core.enums import PaymentGatewayType, PaymentMethodKind


class PaymentMethodMarkup(BaseSql, TimestampMixin):
    __tablename__ = "payment_method_markups"
    __table_args__ = (
        CheckConstraint(f"percent > 0 AND percent <= {MAX_MARKUP_PERCENT}", name="percent_range"),
        # NULL method: the gateway as a whole, YooKassa's full payment page included
        UniqueConstraint("gateway_type", "method", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    gateway_type: Mapped[PaymentGatewayType]
    method: Mapped[Optional[PaymentMethodKind]]
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
