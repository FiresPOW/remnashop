from decimal import Decimal

from app.core.actor import Actor
from app.core.constants import ZERO_AMOUNT
from app.core.db.uow import UnitOfWork
from app.core.enums import ReferralRewardType
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.referrals.dto import DetachInvitedUserPreviewDto, InvitedUserLinkDto
from app.modules.referrals.linking import link_parties, own_link
from app.modules.referrals.repository import ReferralRepository
from app.modules.users import UserRepository


class PreviewDetachInvitedUserUseCase(UseCase[InvitedUserLinkDto, DetachInvitedUserPreviewDto]):
    required_permission = Permission.REFERRALS_INVITED_DETACH_PREVIEW

    def __init__(
        self,
        referral_repository: ReferralRepository,
        user_repository: UserRepository,
        uow: UnitOfWork,
    ) -> None:
        self._referral_repository = referral_repository
        self._user_repository = user_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: InvitedUserLinkDto) -> DetachInvitedUserPreviewDto:
        async with self._uow:
            await link_parties(self._user_repository, actor, data, for_update=False)
            edge = await own_link(self._referral_repository, data.referrer_id, data.referred_id)
            totals = await self._referral_repository.reward_totals_by_referral([edge.id])
        amounts = totals[edge.id].amounts if edge.id in totals else {}
        return DetachInvitedUserPreviewDto(
            bonus_days=int(amounts.get(ReferralRewardType.EXTRA_DAYS, Decimal(0))),
            points=amounts.get(ReferralRewardType.POINTS, ZERO_AMOUNT),
        )
