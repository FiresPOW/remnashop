from typing import Final, Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1048"
down_revision: Union[str, None] = "1047"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# the guide detail and the switch moved off these: whoever had, lacked or was scoped to the old one
# keeps the same reach over the new one
_SPLIT_PERMISSIONS: Final[dict[str, str]] = {
    "CONNECT_GUIDE_VIEW": "CONNECT_GUIDE_DETAIL_VIEW",
    "CONNECT_GUIDE_MANAGE": "CONNECT_GUIDE_SETTINGS_MANAGE",
}
_PERMISSION_COLUMNS: Final[tuple[tuple[str, str], ...]] = (
    ("users", "permission_grants"),
    ("users", "permission_revokes"),
    ("api_tokens", "scopes"),
)
_SPLIT_UP: Final[list[str]] = [
    f"UPDATE {table} SET {column} = {column} || '[\"{new}\"]'::jsonb "
    f"WHERE {column} @> '[\"{old}\"]'::jsonb AND NOT {column} @> '[\"{new}\"]'::jsonb"
    for table, column in _PERMISSION_COLUMNS
    for old, new in _SPLIT_PERMISSIONS.items()
]
# the new permissions exist only since this revision
_SPLIT_DOWN: Final[list[str]] = [
    f"UPDATE {table} SET {column} = {column} - '{new}' WHERE {column} @> '[\"{new}\"]'::jsonb"
    for table, column in _PERMISSION_COLUMNS
    for new in _SPLIT_PERMISSIONS.values()
]


def upgrade() -> None:
    op.create_table(
        "connect_guides",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("panel_config_uuid", sa.Uuid(), nullable=False),
        sa.Column("catalog", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("pushed_hash", sa.String(length=64), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connect_guides")),
        sa.UniqueConstraint("name", name=op.f("ux_connect_guides_name")),
        sa.UniqueConstraint("panel_config_uuid", name=op.f("ux_connect_guides_panel_config_uuid")),
    )
    op.execute(
        "INSERT INTO connect_guides (name, panel_config_uuid, catalog, created_at, updated_at) "
        "SELECT 'Default', '00000000-0000-0000-0000-000000000000', "
        "(SELECT catalog FROM connect_guide_settings WHERE id = 1), now(), now()"
    )
    op.drop_column("connect_guide_settings", "catalog")
    for statement in _SPLIT_UP:
        op.execute(statement)


def downgrade() -> None:
    for statement in _SPLIT_DOWN:
        op.execute(statement)
    op.add_column(
        "connect_guide_settings",
        sa.Column(
            "catalog", postgresql.JSONB(astext_type=sa.Text()), autoincrement=False, nullable=True
        ),
    )
    op.execute(
        "UPDATE connect_guide_settings SET catalog = "
        "(SELECT catalog FROM connect_guides "
        "WHERE panel_config_uuid = '00000000-0000-0000-0000-000000000000')"
    )
    op.drop_table("connect_guides")
