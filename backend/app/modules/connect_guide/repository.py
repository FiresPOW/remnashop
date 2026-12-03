from typing import Optional
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.errors import constraint_name
from app.core.db.models.connect_guide import ConnectGuide
from app.core.db.models.connect_guide_settings import ConnectGuideSettings
from app.core.db.singleton import SINGLETON_ID, get_or_create_singleton
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.connect_guide.catalog import ConnectCatalog
from app.modules.connect_guide.defaults import DEFAULT_CATALOG
from app.modules.connect_guide.dto import (
    DEFAULT_PANEL_CONFIG_UUID,
    PRIMARY_GUIDE_NAME,
    ConnectGuideDto,
    ConnectGuideSettingsDto,
)


class ConnectGuideRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _to_dto(self, row: ConnectGuide) -> ConnectGuideDto:
        return ConnectGuideDto(
            id=row.id,
            name=row.name,
            panel_config_uuid=row.panel_config_uuid,
            catalog=DEFAULT_CATALOG
            if row.catalog is None
            else ConnectCatalog.model_validate(row.catalog),
            is_builtin=row.catalog is None,
            pushed_hash=row.pushed_hash,
        )

    def _dump(self, catalog: Optional[ConnectCatalog]) -> Optional[dict[str, object]]:
        return None if catalog is None else catalog.model_dump(mode="json")

    async def get_settings(self) -> ConnectGuideSettingsDto:
        row = await self.session.get(ConnectGuideSettings, SINGLETON_ID)
        return ConnectGuideSettingsDto(enabled=row.enabled if row is not None else True)

    async def save_settings(self, enabled: bool) -> ConnectGuideSettingsDto:
        row = await get_or_create_singleton(self.session, ConnectGuideSettings, SINGLETON_ID)
        row.enabled = enabled
        await self.session.flush()
        return ConnectGuideSettingsDto(enabled=row.enabled)

    async def _find_primary(self) -> Optional[ConnectGuide]:
        row: Optional[ConnectGuide] = await self.session.scalar(
            select(ConnectGuide).where(ConnectGuide.panel_config_uuid == DEFAULT_PANEL_CONFIG_UUID)
        )
        return row

    async def get_or_create_primary(self) -> ConnectGuideDto:
        row = await self._find_primary()
        if row is None:
            # conflict-safe: parallel first requests must not fail on the unique uuid
            await self.session.execute(
                pg_insert(ConnectGuide)
                .values(name=PRIMARY_GUIDE_NAME, panel_config_uuid=DEFAULT_PANEL_CONFIG_UUID)
                .on_conflict_do_nothing(index_elements=[ConnectGuide.panel_config_uuid])
            )
            row = await self._find_primary()
        assert row is not None
        return self._to_dto(row)

    async def list(self) -> list[ConnectGuideDto]:
        rows = await self.session.scalars(
            select(ConnectGuide).order_by(
                (ConnectGuide.panel_config_uuid != DEFAULT_PANEL_CONFIG_UUID), ConnectGuide.name
            )
        )
        return [self._to_dto(row) for row in rows]

    async def get_by_id(self, guide_id: int) -> ConnectGuideDto:
        row = await self.session.get(ConnectGuide, guide_id)
        if row is None:
            raise NotFoundError(f"Connect guide '{guide_id}' not found", code=ErrorCode.NOT_FOUND)
        return self._to_dto(row)

    async def find_by_panel_config(self, uuid: UUID) -> Optional[ConnectGuideDto]:
        row = await self.session.scalar(
            select(ConnectGuide).where(ConnectGuide.panel_config_uuid == uuid)
        )
        return None if row is None else self._to_dto(row)

    async def find_by_name(self, name: str) -> Optional[ConnectGuideDto]:
        row = await self.session.scalar(select(ConnectGuide).where(ConnectGuide.name == name))
        return None if row is None else self._to_dto(row)

    async def create(
        self,
        name: str,
        panel_config_uuid: UUID,
        catalog: Optional[ConnectCatalog],
        pushed_hash: Optional[str],
    ) -> ConnectGuideDto:
        row = ConnectGuide(
            name=name,
            panel_config_uuid=panel_config_uuid,
            catalog=self._dump(catalog),
            pushed_hash=pushed_hash,
        )
        self.session.add(row)
        try:
            await self.session.flush()
        except IntegrityError as error:
            # a parallel create or link won the race past the caller's check
            constraint = constraint_name(error)
            if constraint == "ux_connect_guides_panel_config_uuid":
                raise ConflictError(
                    f"Panel config '{panel_config_uuid}' is already linked",
                    code=ErrorCode.CONNECT_GUIDE_ALREADY_LINKED,
                ) from error
            if constraint == "ux_connect_guides_name":
                raise ConflictError(
                    f"Connect guide name '{name}' is taken",
                    code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
                ) from error
            raise
        return self._to_dto(row)

    async def update(
        self, guide_id: int, name: str, catalog: Optional[ConnectCatalog]
    ) -> ConnectGuideDto:
        row = await self.session.get(ConnectGuide, guide_id)
        if row is None:
            raise NotFoundError(f"Connect guide '{guide_id}' not found", code=ErrorCode.NOT_FOUND)
        row.name = name
        row.catalog = self._dump(catalog)
        try:
            await self.session.flush()
        except IntegrityError as error:
            # a parallel rename or create won the race past the caller's check
            if constraint_name(error) == "ux_connect_guides_name":
                raise ConflictError(
                    f"Connect guide name '{name}' is taken",
                    code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
                ) from error
            raise
        return self._to_dto(row)

    async def set_pushed_hash(self, guide_id: int, pushed_hash: str) -> None:
        await self.session.execute(
            update(ConnectGuide).where(ConnectGuide.id == guide_id).values(pushed_hash=pushed_hash)
        )

    async def delete(self, guide_id: int) -> None:
        row = await self.session.get(ConnectGuide, guide_id)
        if row is not None:
            await self.session.delete(row)
            await self.session.flush()
