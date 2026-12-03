from sqlalchemy import Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import BaseSql
from app.core.db.timestamp import TimestampMixin


class ConnectGuideSettings(BaseSql, TimestampMixin):
    __tablename__ = "connect_guide_settings"

    id: Mapped[int] = mapped_column(primary_key=True)

    enabled: Mapped[bool] = mapped_column(Boolean(), default=True, server_default="true")
