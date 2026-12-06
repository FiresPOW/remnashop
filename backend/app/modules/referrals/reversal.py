from decimal import Decimal

from loguru import logger

from app.core.enums import ReferralRewardType
from app.core.ports import EventPublisher
from app.modules.referrals.dto import ReferralRewardDto
from app.modules.referrals.events import ReferralRewardReversedEvent
from app.modules.referrals.repository import ReferralRepository
from app.modules.users import UserRepository


async def reverse_reward(
    referral_repository: ReferralRepository,
    user_repository: UserRepository,
    event_publisher: EventPublisher,
    reward: ReferralRewardDto,
) -> None:
    """Takes back what the reward credited, down to a zero balance."""
    if not await referral_repository.mark_reversed(reward.id):
        return
    if reward.referrer_id is None:
        return
    referrer = await user_repository.find_by_id(reward.referrer_id)
    if referrer is None:
        return
    taken: Decimal
    if reward.type is ReferralRewardType.EXTRA_DAYS:
        taken = Decimal(
            await user_repository.debit_bonus_days_floor(reward.referrer_id, int(reward.amount))
        )
    else:
        taken = await user_repository.debit_points_floor(reward.referrer_id, reward.amount)
    logger.info(
        f"Referral reward '{reward.id}' reversed: took '{taken}' of "
        f"'{reward.amount}' from referrer '{reward.referrer_id}'"
    )
    await event_publisher.publish(
        ReferralRewardReversedEvent(
            user=referrer,
            amount=str(taken),
            reward_type=reward.type,
            payment_key=reward.payment_key,
        )
    )
