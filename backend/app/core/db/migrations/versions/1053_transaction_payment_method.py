from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1053"
down_revision: Union[str, None] = "1052"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_KIND = postgresql.ENUM(
    "SBP", "BANK_CARD", "SBERPAY", "TPAY", "ALFA_PAY", "YOO_MONEY", name="paymentmethodkind"
)


def upgrade() -> None:
    _KIND.create(op.get_bind())
    op.add_column(
        "transactions",
        sa.Column("payment_method", postgresql.ENUM(name="paymentmethodkind", create_type=False)),
    )


def downgrade() -> None:
    op.drop_column("transactions", "payment_method")
    _KIND.drop(op.get_bind())
