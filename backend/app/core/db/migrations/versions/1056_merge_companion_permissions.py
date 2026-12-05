from typing import Final, Sequence, Union

from alembic import op

revision: str = "1056"
down_revision: Union[str, None] = "1055"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# summaries, resets, generated codes and previews now follow their operation's permission:
# the old name is dropped, a revoke of it must not become a revoke of the whole operation
_MERGED: Final[dict[str, str]] = {
    "USERS_STATS_VIEW": "USERS_VIEW",
    "SUBSCRIPTIONS_STATS_VIEW": "SUBSCRIPTIONS_VIEW",
    "PROMOCODES_SUMMARY_VIEW": "PROMOCODES_VIEW",
    "BROADCASTS_SUMMARY_VIEW": "BROADCASTS_VIEW",
    "TRANSACTIONS_SUMMARY_VIEW": "TRANSACTIONS_VIEW",
    "TRANSACTIONS_RECURRING_SUMMARY_VIEW": "TRANSACTIONS_RECURRING_VIEW",
    "REFERRALS_SUMMARY_VIEW": "REFERRALS_LIST",
    "BACKUPS_STATS_VIEW": "BACKUPS_VIEW",
    "AD_LINKS_SUMMARY_VIEW": "AD_LINKS_VIEW",
    "AD_LINKS_STATS_VIEW": "AD_LINKS_DETAIL_VIEW",
    "LOYALTY_SETTINGS_RESET": "LOYALTY_SETTINGS_MANAGE",
    "REFERRALS_SETTINGS_RESET": "REFERRALS_SETTINGS_MANAGE",
    "APPEARANCE_SETTINGS_RESET": "APPEARANCE_SETTINGS_MANAGE",
    "CONNECT_GUIDE_RESET": "CONNECT_GUIDE_MANAGE",
    "BANNERS_RESTORE_DEFAULT": "BANNERS_UPLOAD",
    "DIALOGS_WINDOWS_RESET": "DIALOGS_WINDOWS_UPDATE",
    "TRANSLATIONS_RESET": "TRANSLATIONS_UPDATE",
    "PROMOCODES_GENERATE_CODE": "PROMOCODES_CREATE",
    "AD_LINKS_GENERATE_CODE": "AD_LINKS_CREATE",
    "BROADCASTS_AUDIENCE_PREVIEW": "BROADCASTS_UPDATE",
    "BROADCASTS_EMAIL_PREVIEW": "BROADCASTS_UPDATE",
    "PRICING_PREVIEW_VIEW": "PRICING_VIEW",
    "GATEWAYS_MARKUPS_CLEAR": "GATEWAYS_MARKUPS_SET",
}
# the three images share one permission per action: any old grant, revoke or scope carries over
_RENAMED: Final[dict[str, str]] = {
    "APPEARANCE_LOGO_UPLOAD": "APPEARANCE_IMAGE_UPLOAD",
    "APPEARANCE_LOGO_DELETE": "APPEARANCE_IMAGE_DELETE",
    "APPEARANCE_FAVICON_UPLOAD": "APPEARANCE_IMAGE_UPLOAD",
    "APPEARANCE_FAVICON_DELETE": "APPEARANCE_IMAGE_DELETE",
    "APPEARANCE_APP_ICON_UPLOAD": "APPEARANCE_IMAGE_UPLOAD",
    "APPEARANCE_APP_ICON_DELETE": "APPEARANCE_IMAGE_DELETE",
}
_PERMISSION_COLUMNS: Final[tuple[tuple[str, str], ...]] = (
    ("users", "permission_grants"),
    ("users", "permission_revokes"),
    ("api_tokens", "scopes"),
)


def _add(table: str, column: str, value: str, where: str) -> str:
    return (
        f"UPDATE {table} SET {column} = {column} || '[\"{value}\"]'::jsonb "
        f"WHERE {column} @> '[\"{where}\"]'::jsonb AND NOT {column} @> '[\"{value}\"]'::jsonb"
    )


def _drop(table: str, column: str, value: str) -> str:
    return (
        f"UPDATE {table} SET {column} = {column} - '{value}' "
        f"WHERE {column} @> '[\"{value}\"]'::jsonb"
    )


_UPGRADE: Final[list[str]] = [
    statement
    for table, column in _PERMISSION_COLUMNS
    for statement in (
        *(_add(table, column, new, old) for old, new in _RENAMED.items()),
        *(_drop(table, column, old) for old in (*_RENAMED, *_MERGED)),
    )
]
# back to the split: whoever has, lacks or is scoped to an operation gets the same for every
# permission split off it
_DOWNGRADE: Final[list[str]] = [
    statement
    for table, column in _PERMISSION_COLUMNS
    for statement in (
        *(_add(table, column, old, new) for old, new in (*_RENAMED.items(), *_MERGED.items())),
        *(_drop(table, column, new) for new in sorted(set(_RENAMED.values()))),
    )
]


def upgrade() -> None:
    for statement in _UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in _DOWNGRADE:
        op.execute(statement)
