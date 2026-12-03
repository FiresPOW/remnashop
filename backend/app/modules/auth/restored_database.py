from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import SessionAudience
from app.modules.auth.repository import SessionRepository


async def revoke_restored_sessions(session: AsyncSession) -> None:
    # a session revoked after the snapshot was taken would come back to life
    sessions = SessionRepository(session)
    for audience in SessionAudience:
        await sessions.revoke_all_by_audience(audience)
