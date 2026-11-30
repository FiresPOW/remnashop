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
    "app.core.db.migrations.versions.1051_connect_guides"
)

_VIEW_SPLIT: Final[list[str]] = ["CONNECT_GUIDE_DETAIL_VIEW", "CONNECT_GUIDE_PANEL_CONFIGS_VIEW"]
_MANAGE_SPLIT: Final[list[str]] = [
    "CONNECT_GUIDE_SETTINGS_MANAGE",
    "CONNECT_GUIDE_CREATE",
    "CONNECT_GUIDE_LINK",
    "CONNECT_GUIDE_DELETE",
    "CONNECT_GUIDE_PUSH",
]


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


async def test_split_permissions_follow_the_old_ones_and_go_back(
    session: AsyncSession, user_repository: UserRepository
) -> None:
    granted = await _user(
        user_repository, "cgsplit1", ["CONNECT_GUIDE_VIEW", "CONNECT_GUIDE_MANAGE"], []
    )
    revoked = await _user(
        user_repository, "cgsplit2", None, ["CONNECT_GUIDE_VIEW", "CONNECT_GUIDE_MANAGE"]
    )
    untouched = await _user(user_repository, "cgsplit3", ["PLANS_VIEW"], [])
    token = ApiToken(name="t", token_hash="cg-split-test", scopes=["CONNECT_GUIDE_MANAGE"])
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

    before = await state()
    await _run(session, _MIGRATION._SPLIT_UP)
    # a second run adds nothing twice
    await _run(session, _MIGRATION._SPLIT_UP)
    assert await state() == [
        (["CONNECT_GUIDE_VIEW", "CONNECT_GUIDE_MANAGE", *_VIEW_SPLIT, *_MANAGE_SPLIT], []),
        (None, ["CONNECT_GUIDE_VIEW", "CONNECT_GUIDE_MANAGE", *_VIEW_SPLIT, *_MANAGE_SPLIT]),
        (["PLANS_VIEW"], []),
        ["CONNECT_GUIDE_MANAGE", *_MANAGE_SPLIT],
    ]

    await _run(session, _MIGRATION._SPLIT_DOWN)
    assert await state() == before
