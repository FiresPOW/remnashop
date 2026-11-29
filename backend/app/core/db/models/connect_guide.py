from typing import Any, Optional
from uuid import UUID

from sqlalchemy import String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import CONNECT_GUIDE_NAME_MAX_LENGTH
from app.core.db.base import BaseSql
from app.core.db.timestamp import TimestampMixin


class ConnectGuide(BaseSql, TimestampMixin):
    __tablename__ = "connect_guides"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(CONNECT_GUIDE_NAME_MAX_LENGTH), unique=True)
    # the Remnawave subpage config this guide is linked to; the primary guide holds the nil uuid
    panel_config_uuid: Mapped[UUID] = mapped_column(Uuid(), unique=True)
    # the platform → app → step catalog, saved and read as one bundle; NULL = the built-in default
    catalog: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB())
    # hash of the config last pushed to the panel, to tell a change made in the panel
    pushed_hash: Mapped[Optional[str]] = mapped_column(String(64))
