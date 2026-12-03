from typing import Sequence, Union

from alembic import op

revision: str = "1049"
down_revision: Union[str, None] = "1048"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE legaldocumentkind ADD VALUE IF NOT EXISTS 'RECURRING_TERMS'")
    op.execute("ALTER TYPE legalacceptancetrigger ADD VALUE IF NOT EXISTS 'RECURRING_CONSENT'")


# Postgres can't drop an enum label: both types are rebuilt without them, dropping the rows
# that use them first.
def downgrade() -> None:
    op.execute("DELETE FROM legal_acceptances WHERE trigger = 'RECURRING_CONSENT'")
    op.execute(
        "DELETE FROM legal_acceptances WHERE revision_id IN "
        "(SELECT id FROM legal_document_revisions WHERE kind = 'RECURRING_TERMS')"
    )
    op.execute("DELETE FROM legal_document_revisions WHERE kind = 'RECURRING_TERMS'")
    op.execute("DELETE FROM legal_documents WHERE kind = 'RECURRING_TERMS'")
    _rebuild(
        "legaldocumentkind",
        ("OFFER", "USER_AGREEMENT", "PRIVACY_POLICY"),
        (("legal_documents", "kind"), ("legal_document_revisions", "kind")),
    )
    _rebuild("legalacceptancetrigger", ("SIGN_UP", "PAYMENT"), (("legal_acceptances", "trigger"),))


def _rebuild(name: str, labels: tuple[str, ...], columns: tuple[tuple[str, str], ...]) -> None:
    op.execute(f"ALTER TYPE {name} RENAME TO {name}_old")
    op.execute(f"CREATE TYPE {name} AS ENUM ({', '.join(repr(label) for label in labels)})")
    for table, column in columns:
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {name} USING {column}::text::{name}"
        )
    op.execute(f"DROP TYPE {name}_old")
