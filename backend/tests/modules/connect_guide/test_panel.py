from typing import Any, Optional, cast
from uuid import UUID, uuid4

import httpx
import pytest
from redis.asyncio import Redis
from remnapy import RemnawaveSDK
from remnapy.exceptions import ApiError as RemnawaveApiError

from app.core.constants import REDIS_KEY_PREFIX
from app.modules.connect_guide.dto import DEFAULT_PANEL_CONFIG_UUID
from app.modules.connect_guide.panel import PanelSubpageConfigs
from tests.fakes.remnawave import make_fake_remnawave_transport

_DEFAULT = str(DEFAULT_PANEL_CONFIG_UUID)


def _panel(
    redis: Redis,
    configs: dict[str, dict[str, Any]],
    squads: Optional[list[dict[str, Any]]] = None,
    calls: Optional[list[str]] = None,
) -> PanelSubpageConfigs:
    transport, _, _ = make_fake_remnawave_transport(subpage_configs=configs, external_squads=squads)

    async def record(request: httpx.Request) -> None:
        if calls is not None:
            calls.append(request.url.path)

    client = httpx.AsyncClient(
        transport=transport,
        base_url="http://fake-panel.test/api",
        event_hooks={"request": [record]},
    )
    return PanelSubpageConfigs(RemnawaveSDK(client=client), redis)


async def test_get_missing_config_is_none(redis: Redis) -> None:
    assert await _panel(redis, {}).find_config(uuid4()) is None


async def test_config_without_an_object_is_missing(redis: Redis) -> None:
    uuid = uuid4()
    assert (
        await _panel(redis, {str(uuid): {"name": "Odd", "config": None}}).find_config(uuid) is None
    )


async def test_clone_default_renames(redis: Redis) -> None:
    configs = {_DEFAULT: {"name": "Default", "config": {"a": 1}}}
    clone = await _panel(redis, configs).clone_default("Premium")
    assert configs[str(clone.uuid)] == {"name": "Premium", "config": {"a": 1}}
    assert clone.config == {"a": 1}


async def test_clone_whose_rename_fails_is_deleted(redis: Redis) -> None:
    configs = {_DEFAULT: {"name": "Default", "config": {"a": 1}}}
    transport, _, _ = make_fake_remnawave_transport(subpage_configs=configs)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH":
            return httpx.Response(500, json={"message": "boom"})
        return cast(httpx.Response, transport.handler(request))

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://fake-panel.test/api"
    )
    with pytest.raises(RemnawaveApiError):
        await PanelSubpageConfigs(RemnawaveSDK(client=client), redis).clone_default("Premium")
    assert list(configs) == [_DEFAULT]


async def test_clone_cleanup_failure_keeps_the_rename_error(redis: Redis) -> None:
    configs = {_DEFAULT: {"name": "Default", "config": {"a": 1}}}
    transport, _, _ = make_fake_remnawave_transport(subpage_configs=configs)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH":
            return httpx.Response(500, json={"message": "boom"})
        if request.method == "DELETE":
            raise RuntimeError("cleanup broke")
        return cast(httpx.Response, transport.handler(request))

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://fake-panel.test/api"
    )
    with pytest.raises(RemnawaveApiError):
        await PanelSubpageConfigs(RemnawaveSDK(client=client), redis).clone_default("Premium")


async def test_save_config_replaces_config(redis: Redis) -> None:
    uuid = uuid4()
    configs = {str(uuid): {"name": "Old", "config": {"a": 1}}}
    panel = _panel(redis, configs)
    await panel.save_config(uuid, "New", {"b": 2})
    assert configs[str(uuid)] == {"name": "New", "config": {"b": 2}}
    fetched = await panel.find_config(uuid)
    assert fetched is not None
    assert (fetched.name, fetched.config) == ("New", {"b": 2})
    assert [ref.name for ref in await panel.list_configs()] == ["New"]


async def test_squad_map_is_cached(redis: Redis) -> None:
    squad, config = uuid4(), uuid4()
    calls: list[str] = []
    panel = _panel(redis, {}, [{"uuid": str(squad), "subpageConfigUuid": str(config)}], calls)
    await redis.delete(f"{REDIS_KEY_PREFIX}connect_guide:squad_configs")
    assert await panel.config_for_squad(squad) == config
    assert await panel.config_for_squad(uuid4()) is None
    assert calls.count("/api/external-squads") == 1


async def test_squad_map_panel_down_is_none_and_briefly_cached(redis: Redis) -> None:
    key = f"{REDIS_KEY_PREFIX}connect_guide:squad_configs"
    await redis.delete(key)
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(500)

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://fake-panel.test/api"
    )
    panel = PanelSubpageConfigs(RemnawaveSDK(client=client), redis)
    assert await panel.config_for_squad(UUID(int=1)) is None
    assert await panel.config_for_squad(UUID(int=1)) is None
    assert len(calls) == 1
    assert await redis.get(key) == "{}"
    assert 0 < await redis.ttl(key) <= 10


async def test_squad_without_config_is_none(redis: Redis) -> None:
    squad = uuid4()
    await redis.delete(f"{REDIS_KEY_PREFIX}connect_guide:squad_configs")
    panel = _panel(redis, {}, [{"uuid": str(squad), "subpageConfigUuid": None}])
    assert await panel.config_for_squad(squad) is None


async def test_corrupt_cache_counts_as_miss(redis: Redis) -> None:
    squad, config = uuid4(), uuid4()
    await redis.set(f"{REDIS_KEY_PREFIX}connect_guide:squad_configs", "not json")
    panel = _panel(redis, {}, [{"uuid": str(squad), "subpageConfigUuid": str(config)}])
    assert await panel.config_for_squad(squad) == config


async def test_corrupt_cache_with_panel_down_is_none(redis: Redis) -> None:
    await redis.set(f"{REDIS_KEY_PREFIX}connect_guide:squad_configs", "not json")
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(500)),
        base_url="http://fake-panel.test/api",
    )
    panel = PanelSubpageConfigs(RemnawaveSDK(client=client), redis)
    assert await panel.config_for_squad(uuid4()) is None


async def test_squad_map_unparseable_answer_is_none(redis: Redis) -> None:
    await redis.delete(f"{REDIS_KEY_PREFIX}connect_guide:squad_configs")
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"odd": 1})),
        base_url="http://fake-panel.test/api",
    )
    panel = PanelSubpageConfigs(RemnawaveSDK(client=client), redis)
    assert await panel.config_for_squad(uuid4()) is None
