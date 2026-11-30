import asyncio
from typing import Final

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import AppConfig
from app.core.db.models import User
from app.core.db.models.user_session import UserSession
from app.core.db.uow import UnitOfWork
from app.core.security import hash_refresh_token
from app.modules.auth.repository import SessionRepository
from app.modules.auth.session_issuer import IssuedSession, SessionIssuer
from app.modules.auth.usecases import RefreshSessionUseCase
from app.modules.users.dto import CreateUserDto
from app.modules.users.repository import UserRepository
from tests.fakes.events import RecordingEventPublisher

_RACE_TELEGRAM_ID: Final[int] = 810_901


def _refresh(session: AsyncSession, config: AppConfig) -> RefreshSessionUseCase:
    uow = UnitOfWork(session)
    repository = SessionRepository(session)
    return RefreshSessionUseCase(
        repository, SessionIssuer(repository, uow, config), uow, RecordingEventPublisher()
    )


async def test_concurrent_refreshes_keep_the_presented_token_in_grace(
    engine: AsyncEngine, config: AppConfig
) -> None:
    # each refresh gets its own connection, as two requests would; rows are
    # committed for real and removed by hand
    try:
        async with engine.connect() as first_conn, engine.connect() as second_conn:
            first = AsyncSession(bind=first_conn, expire_on_commit=False)
            second = AsyncSession(bind=second_conn, expire_on_commit=False)
            async with UnitOfWork(first):
                user = await UserRepository(first).create(
                    CreateUserDto(name="refresh-race", telegram_id=_RACE_TELEGRAM_ID)
                )
            first_repository = SessionRepository(first)
            issued = await SessionIssuer(first_repository, UnitOfWork(first), config).issue(
                user.id, "127.0.0.1", None
            )

            results: list[IssuedSession] = await asyncio.gather(
                *(
                    _refresh(session, config).execute(issued.refresh_token, "127.0.0.1", None)
                    for session in (first, second)
                )
            )

            row = await first.scalar(select(UserSession).where(UserSession.id == issued.session_id))
            assert row is not None
            # the second request rotated through the grace window instead of
            # replacing the first one's token as the previous hash
            assert row.previous_refresh_token_hash == hash_refresh_token(issued.refresh_token)
            assert row.refresh_token_hash in {
                hash_refresh_token(result.refresh_token) for result in results
            }
            await first.close()
            await second.close()
    finally:
        async with engine.begin() as cleanup:
            # cascades to the session
            await cleanup.execute(delete(User).where(User.telegram_id == _RACE_TELEGRAM_ID))
