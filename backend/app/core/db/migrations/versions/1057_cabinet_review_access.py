from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

import app.core.db.encrypted_string

revision: str = "1057"
down_revision: Union[str, None] = "1056"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "cabinet_auth_settings", sa.Column("review_login", sa.String(length=32), nullable=True)
    )
    op.add_column(
        "cabinet_auth_settings",
        sa.Column("review_password", app.core.db.encrypted_string.EncryptedString(), nullable=True),
    )
    op.add_column(
        "cabinet_auth_settings",
        sa.Column("review_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("is_review_account", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_index(
        "ux_users_review_account",
        "users",
        ["is_review_account"],
        unique=True,
        postgresql_where=sa.text("is_review_account AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ux_users_review_account",
        table_name="users",
        postgresql_where=sa.text("is_review_account AND deleted_at IS NULL"),
    )
    op.drop_column("users", "is_review_account")
    op.drop_column("cabinet_auth_settings", "review_expires_at")
    op.drop_column("cabinet_auth_settings", "review_password")
    op.drop_column("cabinet_auth_settings", "review_login")
