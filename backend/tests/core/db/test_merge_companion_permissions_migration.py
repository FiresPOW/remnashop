import importlib
from types import ModuleType
from typing import Final, Optional

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.models.api_token import ApiToken
from app.core.db.models.user import User
from app.core.enums import Locale, Role
from app.modules.users.dto import CreateUserDto
from app.modules.users.repository import UserRepository

_MIGRATION: Final[ModuleType] = importlib.import_module(
    "app.core.db.migrations.versions.1056_merge_companion_permissions"
)


async def _user(
    repository: UserRepository, login: str, grants: Optional[list[str]], revokes: list[str]
) -> int:
    user = await repository.create(
        CreateUserDto(
            login=login,
            password_hash="x",
            name=login,
            role=Role.ADMIN,
            language=Locale.EN,
            permission_grants=grants,
            permission_revokes=revokes,
        )
    )
    return user.id


async def _run(session: AsyncSession, statements: list[str]) -> None:
    for statement in statements:
        await session.execute(text(statement))


async def test_merged_names_are_dropped_and_image_ones_carried_over(
    session: AsyncSession, user_repository: UserRepository
) -> None:
    granted = await _user(
        user_repository, "pmerge1", ["APPEARANCE_LOGO_UPLOAD", "USERS_STATS_VIEW"], []
    )
    # a revoked summary must not take the whole list away
    revoked = await _user(
        user_repository, "pmerge2", None, ["USERS_STATS_VIEW", "APPEARANCE_FAVICON_DELETE"]
    )
    untouched = await _user(user_repository, "pmerge3", ["PLANS_VIEW"], [])
    token = ApiToken(
        name="t",
        token_hash="perm-merge-test",
        scopes=["APPEARANCE_LOGO_UPLOAD", "APPEARANCE_APP_ICON_UPLOAD", "PROMOCODES_GENERATE_CODE"],
    )
    session.add(token)
    await session.flush()
    token_id = token.id

    async def state() -> list[object]:
        rows = await session.execute(
            select(User.id, User.permission_grants, User.permission_revokes).where(
                User.id.in_([granted, revoked, untouched])
            )
        )
        users = {row.id: (row.permission_grants, row.permission_revokes) for row in rows}
        scopes = await session.scalar(select(ApiToken.scopes).where(ApiToken.id == token_id))
        return [users[granted], users[revoked], users[untouched], scopes]

    await _run(session, _MIGRATION._UPGRADE)
    # a second run changes nothing
    await _run(session, _MIGRATION._UPGRADE)

    assert await state() == [
        (["APPEARANCE_IMAGE_UPLOAD"], []),
        (None, ["APPEARANCE_IMAGE_DELETE"]),
        (["PLANS_VIEW"], []),
        ["APPEARANCE_IMAGE_UPLOAD"],
    ]

    await _run(session, _MIGRATION._DOWNGRADE)
    granted_after, revoked_after, untouched_after, scopes_after = await state()
    assert set(granted_after[0]) == {
        "APPEARANCE_LOGO_UPLOAD",
        "APPEARANCE_FAVICON_UPLOAD",
        "APPEARANCE_APP_ICON_UPLOAD",
    }
    assert set(revoked_after[1]) == {
        "APPEARANCE_LOGO_DELETE",
        "APPEARANCE_FAVICON_DELETE",
        "APPEARANCE_APP_ICON_DELETE",
    }
    assert untouched_after == (["PLANS_VIEW"], [])
    assert set(scopes_after) == {
        "APPEARANCE_LOGO_UPLOAD",
        "APPEARANCE_FAVICON_UPLOAD",
        "APPEARANCE_APP_ICON_UPLOAD",
    }
