from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.referrals.dto import AttachInvitedUserPreviewDto, InvitedUserLinkDto
from app.modules.referrals.linking import (
    current_link_for_attach,
    link_parties,
    unrewarded_past_payments,
)
from app.modules.referrals.repository import ReferralRepository
from app.modules.transactions import TransactionRepository
from app.modules.users import UserRepository, visible_user


class PreviewAttachInvitedUserUseCase(UseCase[InvitedUserLinkDto, AttachInvitedUserPreviewDto]):
    required_permission = Permission.REFERRALS_INVITED_ATTACH_PREVIEW

    def __init__(
        self,
        referral_repository: ReferralRepository,
        user_repository: UserRepository,
        transaction_repository: TransactionRepository,
        uow: UnitOfWork,
    ) -> None:
        self._referral_repository = referral_repository
        self._user_repository = user_repository
        self._transaction_repository = transaction_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: InvitedUserLinkDto) -> AttachInvitedUserPreviewDto:
        async with self._uow:
            referrer, user = await link_parties(
                self._user_repository, actor, data, for_update=False
            )
            settings = await self._referral_repository.get_settings()
            edge = await current_link_for_attach(
                self._referral_repository, settings, referrer, user
            )
            has_referrer = edge is not None and edge.referrer_id is not None
            current_referrer = (
                await self._user_repository.find_by_id(edge.referrer_id)
                if edge is not None and edge.referrer_id is not None
                else None
            )
            payments = (
                await unrewarded_past_payments(
                    self._referral_repository, self._transaction_repository, user.id
                )
                if settings.enabled
                else []
            )
        return AttachInvitedUserPreviewDto(
            has_referrer=has_referrer,
            current_referrer=visible_user(actor, current_referrer),
            invitee_reward_type=settings.invitee_reward_type,
            invitee_reward_amount=settings.invitee_reward_amount if settings.enabled else 0,
            past_paid_orders=len(payments),
        )
