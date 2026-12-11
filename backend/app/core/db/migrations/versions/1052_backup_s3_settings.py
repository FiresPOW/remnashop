from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core.db.encrypted_string import EncryptedString

revision: str = "1052"
down_revision: Union[str, None] = "1051"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "backup_runs", sa.Column("s3_uploaded_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("backup_runs", sa.Column("s3_error", sa.String(), nullable=True))
    op.add_column(
        "backup_settings",
        sa.Column("s3_enabled", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "backup_settings",
        sa.Column(
            "s3_addressing_style", sa.String(length=7), server_default="path", nullable=False
        ),
    )
    op.add_column(
        "backup_settings", sa.Column("s3_endpoint", sa.String(length=2048), nullable=True)
    )
    op.add_column("backup_settings", sa.Column("s3_bucket", sa.String(length=63), nullable=True))
    op.add_column("backup_settings", sa.Column("s3_region", sa.String(length=64), nullable=True))
    op.add_column("backup_settings", sa.Column("s3_access_key", EncryptedString(), nullable=True))
    op.add_column("backup_settings", sa.Column("s3_secret_key", EncryptedString(), nullable=True))
    op.add_column(
        "backup_settings",
        sa.Column("s3_database", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "backup_settings",
        sa.Column("s3_assets", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("backup_settings", "s3_assets")
    op.drop_column("backup_settings", "s3_database")
    op.drop_column("backup_settings", "s3_secret_key")
    op.drop_column("backup_settings", "s3_access_key")
    op.drop_column("backup_settings", "s3_region")
    op.drop_column("backup_settings", "s3_bucket")
    op.drop_column("backup_settings", "s3_endpoint")
    op.drop_column("backup_settings", "s3_addressing_style")
    op.drop_column("backup_settings", "s3_enabled")
    op.drop_column("backup_runs", "s3_error")
    op.drop_column("backup_runs", "s3_uploaded_at")
