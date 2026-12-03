from typing import Any
from uuid import uuid4

import pytest
from remnapy.exceptions import ApiError as RemnawaveApiError
from remnapy.exceptions import ApiErrorResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.uow import UnitOfWork
from app.core.enums import Role
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError
from app.modules.connect_guide.dto import (
    DEFAULT_PANEL_CONFIG_UUID,
    ConnectGuideSettingsDto,
    CreateConnectGuideDto,
    ImportSkipReason,
    LinkConnectGuideDto,
    PanelState,
)
from app.modules.connect_guide.panel_format import (
    from_panel_config,
    platforms_hash,
    to_panel_config,
)
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository
from app.modules.connect_guide.usecases import (
    CreateConnectGuideUseCase,
    DeleteConnectGuideUseCase,
    LinkConnectGuideUseCase,
    ListConnectGuidesUseCase,
    ListPanelConfigsUseCase,
    UpdateConnectGuideSettingsUseCase,
)
from app.modules.users.dto import UserDto
from tests.fakes.events import RecordingEventPublisher
from tests.fakes.subpage_configs import FakePanelSubpageConfigs, FakeShopBranding

OWNER = UserDto(name="owner", role=Role.OWNER)


def _config(button: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": "1",
        "locales": ["en"],
        "svgLibrary": {},
        "platforms": {
            "ios": {
                "displayName": {"en": "iOS"},
                "svgIconKey": "plus",
                "apps": [
                    {
                        "name": "Happ",
                        "featured": True,
                        "blocks": [
                            {
                                "title": {"en": "Add"},
                                "description": {"en": "Add"},
                                "svgIconKey": "plus",
                                "svgIconColor": "cyan",
                                "buttons": [button],
                            }
                        ],
                    }
                ],
            }
        },
    }


_COPY = {
    "type": "copyButton",
    "text": {"en": "Copy"},
    "link": "{{SUBSCRIPTION_LINK}}",
    "svgIconKey": "plus",
}
_HTTP = {
    "type": "external",
    "text": {"en": "Get"},
    "link": "http://example.com",
    "svgIconKey": "plus",
}


class _Env:
    def __init__(self, session: AsyncSession, uow: UnitOfWork) -> None:
        self.repository = ConnectGuideRepository(session)
        self.panel = FakePanelSubpageConfigs(
            configs={DEFAULT_PANEL_CONFIG_UUID: ("Default", _config(_COPY))}
        )
        self.publisher = RecordingEventPublisher()
        sync = GuidePanelSync(self.panel, self.repository, uow, FakeShopBranding())
        repo, pub = self.repository, self.publisher
        self.list = ListConnectGuidesUseCase(repo, uow)
        self.settings = UpdateConnectGuideSettingsUseCase(repo, pub, uow)
        self.create = CreateConnectGuideUseCase(repo, self.panel, sync, pub, uow)
        self.link = LinkConnectGuideUseCase(repo, self.panel, pub, uow)
        self.delete = DeleteConnectGuideUseCase(repo, pub, uow)
        self.configs = ListPanelConfigsUseCase(repo, self.panel, uow)


@pytest.fixture
def env(session: AsyncSession, uow: UnitOfWork) -> _Env:
    return _Env(session, uow)


async def test_list_creates_primary(env: _Env) -> None:
    result = await env.list(OWNER, None)
    assert result.total == 1
    assert result.items[0].is_primary
    assert result.enabled is True


async def test_settings_switch_publishes(env: _Env) -> None:
    saved = await env.settings(OWNER, ConnectGuideSettingsDto(enabled=False))
    assert saved.enabled is False
    assert (await env.list(OWNER, None)).enabled is False
    assert env.publisher.events[0].action == "settings"


async def test_create_clones_default_and_pushes(env: _Env) -> None:
    detail = await env.create(OWNER, CreateConnectGuideDto(name="Mine"))
    assert detail.is_builtin
    assert detail.panel_state == PanelState.SYNCED
    assert env.panel.configs[detail.panel_config_uuid][0] == "Mine"
    assert env.publisher.events[0].action == "create"


async def test_create_whose_first_push_fails_is_not_pushed(env: _Env) -> None:
    env.panel.fail_on = "save_config"
    env.panel.fail_with = RemnawaveApiError(400, ApiErrorResponse(message="bad"))
    detail = await env.create(OWNER, CreateConnectGuideDto(name="Mine"))
    assert detail.panel_state == PanelState.NOT_PUSHED


async def test_create_refuses_a_name_the_panel_already_has(env: _Env) -> None:
    env.panel.configs[uuid4()] = ("Premium", {})
    before = len(env.panel.configs)
    with pytest.raises(ConflictError) as raised:
        await env.create(OWNER, CreateConnectGuideDto(name="Premium"))
    assert raised.value.code == ErrorCode.CONNECT_GUIDE_NAME_TAKEN
    assert len(env.panel.configs) == before


@pytest.mark.parametrize("name", ["Default", "Taken"])
async def test_create_name_taken_does_not_touch_panel(env: _Env, name: str) -> None:
    await env.repository.create("Taken", uuid4(), None, None)
    before = len(env.panel.configs)
    with pytest.raises(ConflictError) as raised:
        await env.create(OWNER, CreateConnectGuideDto(name=name))
    assert raised.value.code == ErrorCode.CONNECT_GUIDE_NAME_TAKEN
    assert len(env.panel.configs) == before


async def test_link_imports_and_reports(env: _Env) -> None:
    uuid = uuid4()
    env.panel.configs[uuid] = ("Theirs", _config(_HTTP))
    linked = await env.link(OWNER, LinkConnectGuideDto(panel_config_uuid=uuid))
    assert linked.guide.name == "Theirs"
    assert [item.reason for item in linked.skipped] == [ImportSkipReason.NOT_HTTPS]
    assert linked.guide.panel_state == PanelState.NOT_PUSHED
    assert linked.guide.pushed_hash == platforms_hash(env.panel.configs[uuid][1])
    assert env.publisher.events[0].action == "link"


async def test_link_without_loss_is_synced(env: _Env) -> None:
    uuid = uuid4()
    raw = _config(_COPY)
    # a config this importer fully understands: its own output
    clean = to_panel_config(raw, from_panel_config(raw).catalog)
    env.panel.configs[uuid] = ("Theirs", clean)
    linked = await env.link(OWNER, LinkConnectGuideDto(panel_config_uuid=uuid))
    assert not linked.skipped
    assert linked.guide.panel_state == PanelState.SYNCED


async def test_link_twice_conflicts(env: _Env) -> None:
    uuid = uuid4()
    env.panel.configs[uuid] = ("Theirs", _config(_COPY))
    await env.link(OWNER, LinkConnectGuideDto(panel_config_uuid=uuid))
    with pytest.raises(ConflictError) as raised:
        await env.link(OWNER, LinkConnectGuideDto(panel_config_uuid=uuid))
    assert raised.value.code == ErrorCode.CONNECT_GUIDE_ALREADY_LINKED


async def test_link_resolves_a_taken_name(env: _Env) -> None:
    name = "x" * 30
    await env.repository.create(name, uuid4(), None, None)
    uuids = [uuid4(), uuid4()]
    for uuid in uuids:
        env.panel.configs[uuid] = (name, _config(_COPY))
    names = [
        (await env.link(OWNER, LinkConnectGuideDto(panel_config_uuid=uuid))).guide.name
        for uuid in uuids
    ]
    assert names == ["x" * 28 + " 2", "x" * 28 + " 3"]


async def test_delete_primary_refused(env: _Env) -> None:
    primary = await env.repository.get_or_create_primary()
    with pytest.raises(ConflictError) as raised:
        await env.delete(OWNER, primary.id)
    assert raised.value.code == ErrorCode.CONNECT_GUIDE_PRIMARY_LOCKED


async def test_delete_unlinks_only(env: _Env) -> None:
    detail = await env.create(OWNER, CreateConnectGuideDto(name="Mine"))
    await env.delete(OWNER, detail.id)
    assert detail.panel_config_uuid in env.panel.configs
    assert await env.repository.find_by_name("Mine") is None
    assert env.publisher.events[-1].action == "delete"


async def test_panel_configs_mark_linked(env: _Env) -> None:
    primary = await env.repository.get_or_create_primary()
    other = uuid4()
    env.panel.configs[other] = ("Other", _config(_COPY))
    configs = {item.uuid: item for item in await env.configs(OWNER, None)}
    assert configs[DEFAULT_PANEL_CONFIG_UUID].linked_guide_id == primary.id
    assert configs[other].linked_guide_id is None
