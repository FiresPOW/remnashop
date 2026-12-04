from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1055"
down_revision: Union[str, None] = "1054"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "payment_method_markups",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "gateway_type",
            postgresql.ENUM(name="payment_gateway_type", create_type=False),
            nullable=False,
        ),
        sa.Column("method", postgresql.ENUM(name="paymentmethodkind", create_type=False)),
        sa.Column("percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("timezone('UTC', now())"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("timezone('UTC', now())"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "percent > 0 AND percent <= 500",
            name=op.f("ck_payment_method_markups_percent_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_method_markups")),
        sa.UniqueConstraint(
            "gateway_type",
            "method",
            name=op.f("ux_payment_method_markups_gateway_type_method"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.add_column(
        "transactions",
        sa.Column(
            "method_markup_percent",
            sa.Numeric(precision=5, scale=2),
            server_default="0",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("transactions", "method_markup_percent")
    op.drop_table("payment_method_markups")
