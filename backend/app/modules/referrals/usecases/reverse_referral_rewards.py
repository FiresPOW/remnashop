from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.usecase import UseCase
from app.modules.referrals.dto import ReverseReferralRewardsDto
from app.modules.referrals.repository import ReferralRepository
from app.modules.referrals.reversal import reverse_reward
from app.modules.users import UserRepository


class ReverseReferralRewardsUseCase(UseCase[ReverseReferralRewardsDto, None]):
    required_permission = None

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

    async def _execute(self, actor: Actor, data: ReverseReferralRewardsDto) -> None:
        async with self._uow:
            rewards = await self._referral_repository.list_active_rewards_by_payment_key(
                data.payment_key
            )
        for reward in rewards:
            async with self._uow:
                await reverse_reward(
                    self._referral_repository,
                    self._user_repository,
                    self._event_publisher,
                    reward,
                )
