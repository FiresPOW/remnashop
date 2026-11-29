import json
from typing import Any, Final, Optional
from uuid import UUID

from loguru import logger
from redis.asyncio import Redis
from redis.exceptions import RedisError
from remnapy import RemnawaveSDK
from remnapy.exceptions import NotFoundError
from remnapy.models import (
    CloneSubscriptionPageConfigRequestDto,
    UpdateSubscriptionPageConfigRequestDto,
)

from app.core.constants import REDIS_KEY_PREFIX
from app.modules.connect_guide.dto import (
    DEFAULT_PANEL_CONFIG_UUID,
    PanelConfigRefDto,
    PanelSubpageConfigDto,
)

_SQUAD_CONFIGS_KEY: Final[str] = f"{REDIS_KEY_PREFIX}connect_guide:squad_configs"
# the cabinet resolves a customer's guide on every open; a re-pointed squad shows within a minute
_SQUAD_CONFIGS_TTL_S: Final[int] = 60


class PanelSubpageConfigs:
    """The panel's subscription-page configs and the external squads pointing at them."""

    def __init__(self, remnawave_sdk: RemnawaveSDK, redis: Redis) -> None:
        self._remnawave_sdk = remnawave_sdk
        self._redis = redis

    async def list_configs(self) -> list[PanelConfigRefDto]:
        response = await self._remnawave_sdk.subscription_page_config.get_all_configs()
        return [PanelConfigRefDto(uuid=item.uuid, name=item.name) for item in response.configs]

    async def get_config(self, uuid: UUID) -> Optional[PanelSubpageConfigDto]:
        """None when the config is gone or holds no object."""
        try:
            response = await self._remnawave_sdk.subscription_page_config.get_config_by_uuid(uuid)
        except NotFoundError:
            return None
        if not isinstance(response.config, dict):
            return None
        return PanelSubpageConfigDto(uuid=response.uuid, name=response.name, config=response.config)

    async def clone_default(self, name: str) -> UUID:
        api = self._remnawave_sdk.subscription_page_config
        clone = await api.clone_config(
            CloneSubscriptionPageConfigRequestDto(clone_from_uuid=DEFAULT_PANEL_CONFIG_UUID)
        )
        await api.update_config(UpdateSubscriptionPageConfigRequestDto(uuid=clone.uuid, name=name))
        return clone.uuid

    async def save_config(self, uuid: UUID, name: str, config: dict[str, Any]) -> None:
        await self._remnawave_sdk.subscription_page_config.update_config(
            UpdateSubscriptionPageConfigRequestDto(uuid=uuid, name=name, config=config)
        )

    async def config_for_squad(self, squad: UUID) -> Optional[UUID]:
        """None when the squad has no config of its own or the panel can't be read."""
        mapping = await self._cached_mapping()
        if mapping is None:
            try:
                response = await self._remnawave_sdk.external_squads.get_external_squads()
            except Exception as error:
                logger.warning(f"Panel external squads unreadable: {error}")
                return None
            mapping = {
                str(item.uuid): str(item.subpage_config_uuid) if item.subpage_config_uuid else None
                for item in response.external_squads
            }
            try:
                await self._redis.set(
                    _SQUAD_CONFIGS_KEY, json.dumps(mapping), ex=_SQUAD_CONFIGS_TTL_S
                )
            except RedisError as error:
                logger.warning(f"Squad config cache not written: {error}")
        config = mapping.get(str(squad))
        return UUID(config) if config else None

    async def _cached_mapping(self) -> Optional[dict[str, Optional[str]]]:
        try:
            cached = await self._redis.get(_SQUAD_CONFIGS_KEY)
            return None if cached is None else dict(json.loads(cached))
        except (RedisError, ValueError, TypeError) as error:
            logger.warning(f"Squad config cache unreadable: {error}")
            return None
