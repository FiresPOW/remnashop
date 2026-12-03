from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils.time import datetime_now
from app.modules.event_log.outbox_repository import EventOutboxRepository


async def close_restored_outbox(session: AsyncSession) -> None:
    # the snapshot's unsent events already went out before it was taken back
    await EventOutboxRepository(session).mark_all_processed(datetime_now())
