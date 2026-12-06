from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.referrals.dto import DetachInvitedUserDto, InvitedUserLinkDto
from app.modules.referrals.events import InvitedUserLinkChangedEvent
from app.modules.referrals.linking import link_parties, own_link
from app.modules.referrals.repository import ReferralRepository
from app.modules.referrals.reversal import reverse_reward
from app.modules.users import UserRepository


class DetachInvitedUserUseCase(UseCase[DetachInvitedUserDto, None]):
    required_permission = Permission.REFERRALS_INVITED_DETACH

    def __init__(
        self,
        referral_repository: ReferralRepository,
        user_repository: UserRepository,
        uow: UnitOfWork,
        event_publisher: EventPublisher,
    ) -> None:
        self._referral_repository = referral_repository
        self._user_repository = user_repository
        self._uow = uow
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: DetachInvitedUserDto) -> None:
        async with self._uow:
            _, user = await link_parties(
                self._user_repository,
                actor,
                InvitedUserLinkDto(referrer_id=data.referrer_id, referred_id=data.referred_id),
                for_update=True,
            )
            edge = await own_link(self._referral_repository, data.referrer_id, data.referred_id)
            if data.reverse_rewards:
                for reward in await self._referral_repository.list_active_rewards_by_referral(
                    edge.id
                ):
                    await reverse_reward(
                        self._referral_repository,
                        self._user_repository,
                        self._event_publisher,
                        reward,
                    )
            # the user's own invitees stay theirs, the user now heads the chain
            await self._referral_repository.delete_referral(edge.id)
            settings = await self._referral_repository.get_settings()
            await self._referral_repository.relevel_downline(
                user.id, base_level=0, max_level=settings.max_level
            )
            await self._event_publisher.publish(
                InvitedUserLinkChangedEvent(
                    actor=actor,
                    target=user,
                    action="detach",
                    referrer_id=data.referrer_id,
                    rewards_reversed=data.reverse_rewards,
                )
            )
        logger.info(f"{actor.log} Detached user '{user.id}' from referrer '{data.referrer_id}'")
