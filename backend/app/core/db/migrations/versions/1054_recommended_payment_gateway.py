from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1054"
down_revision: Union[str, None] = "1053"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "payment_gateways",
        sa.Column("is_recommended", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "payment_gateways",
        sa.Column(
            "recommended_method", postgresql.ENUM(name="paymentmethodkind", create_type=False)
        ),
    )
    op.create_index(
        "ux_payment_gateways_recommended",
        "payment_gateways",
        ["is_recommended"],
        unique=True,
        postgresql_where=sa.text("is_recommended"),
    )


def downgrade() -> None:
    op.drop_index("ux_payment_gateways_recommended", table_name="payment_gateways")
    op.drop_column("payment_gateways", "recommended_method")
    op.drop_column("payment_gateways", "is_recommended")
