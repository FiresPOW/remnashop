import { TriangleAlert, UserPlus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { attachInvitedUser, getAttachInvitedPreview } from "@entities/referrals/api";
import type { UserBase } from "@entities/user/api";
import { userLabel } from "@entities/user/display";
import { usePermissions } from "@entities/user/use-current-user";
import { UserPicker } from "@features/user-merge/MergeAccountsDialog";
import { formatReward } from "@features/user-referrals/format";
import { ToggleRow } from "@features/user-referrals/ToggleRow";
import { ApiError, getErrorMessage } from "@shared/api/http";
import { toast } from "@shared/lib/toast";
import { useAsyncResource } from "@shared/lib/use-async-resource";
import { GLASS_DIALOG_BODY_CLASS, GLASS_DIALOG_FOOTER_CLASS } from "@shared/ui/classes";
import { Button } from "@shared/ui/Button";
import { DialogHeader } from "@shared/ui/glass/DialogHeader";
import { DialogCard } from "@shared/ui/glass/DialogCard";
import { ErrorState } from "@shared/ui/glass/EmptyState";
import { Modal } from "@shared/ui/Modal";
import { useModalClose } from "@shared/ui/modal-hooks";
import { Spinner } from "@shared/ui/Spinner";
import { UserRow } from "@shared/ui/UserRow";

interface AttachInvitedDialogProps {
  userId: number;
  onAttached: () => void;
  onClose: () => void;
}

export function AttachInvitedDialog({ userId, onAttached, onClose }: AttachInvitedDialogProps) {
  const { t } = useTranslation();
  const [invitee, setInvitee] = useState<UserBase | null>(null);
  const includeStaff = usePermissions().includes("ADMINS_MANAGE");
  return (
    <Modal onClose={onClose} size="sm" scrollable>
      <DialogHeader icon={UserPlus} title={t("referrals.attach.title")} />
      {invitee ? (
        <AttachStep userId={userId} invitee={invitee} onAttached={onAttached} onChange={() => setInvitee(null)} />
      ) : (
        <UserPicker excludeId={userId} includeStaff={includeStaff} onPick={setInvitee} />
      )}
    </Modal>
  );
}

function AttachStep({
  userId,
  invitee,
  onAttached,
  onChange,
}: {
  userId: number;
  invitee: UserBase;
  onAttached: () => void;
  onChange: () => void;
}) {
  const { t } = useTranslation();
  const close = useModalClose();
  const [reassign, setReassign] = useState(false);
  const [rewardInvitee, setRewardInvitee] = useState(false);
  const [rewardPast, setRewardPast] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // a refusal (a cycle, already theirs) is shown in place of the choices
  const [preview] = useAsyncResource(
    (signal) =>
      getAttachInvitedPreview(userId, invitee.id, signal).catch((err: unknown) => {
        if (err instanceof ApiError) return getErrorMessage(err, t("referrals.attach.error"));
        throw err;
      }),
    { deps: [invitee.id] },
  );
  const data = preview.kind === "ready" && typeof preview.data !== "string" ? preview.data : null;
  const current = data?.current_referrer ?? null;
  // a staff referrer may be hidden from this admin: the link is still there to reassign
  const hasReferrer = data?.has_referrer ?? false;

  const handleAttach = async () => {
    setIsSubmitting(true);
    try {
      await attachInvitedUser(userId, {
        referred_id: invitee.id,
        reassign,
        reward_invitee: rewardInvitee,
        reward_past_payments: rewardPast,
      });
      toast.success(t("referrals.attach.done"));
      onAttached();
      close();
    } catch (err) {
      toast.error(getErrorMessage(err, t("referrals.attach.error")));
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <div className={`${GLASS_DIALOG_BODY_CLASS} flex flex-col gap-3 text-sm`}>
        <DialogCard>
          <UserRow
            name={userLabel(invitee, invitee.id, t)}
            unnamed={!invitee.name && !invitee.login}
            subtitle={[`#${invitee.id}`, invitee.username ? `@${invitee.username}` : invitee.email].filter(Boolean).join(" · ")}
            aside={
              <Button variant="secondary" size="sm" data-row-button disabled={isSubmitting} onClick={onChange}>
                {t("referrals.attach.change")}
              </Button>
            }
          />
        </DialogCard>
        {preview.kind === "loading" && <Spinner size="card" />}
        {preview.kind === "error" && <ErrorState text={t("common.errors.generic")} />}
        {preview.kind === "ready" && typeof preview.data === "string" && <ErrorState text={preview.data} />}
        {hasReferrer && (
          <p className="flex items-start gap-2 rounded-xl bg-warning/10 px-3 py-2.5 text-warning">
            <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
            {current
              ? t("referrals.attach.currentReferrer", { name: userLabel(current, current.id, t), id: current.id })
              : t("referrals.attach.hiddenReferrer")}
          </p>
        )}
        {data && (hasReferrer || data.invitee_reward_amount > 0 || data.past_paid_orders > 0) && (
          <DialogCard variant="form">
            {hasReferrer && (
              <ToggleRow
                label={t("referrals.attach.reassign")}
                hint={t("referrals.attach.reassignHint")}
                checked={reassign}
                onChange={setReassign}
                disabled={isSubmitting}
              />
            )}
            {data.invitee_reward_amount > 0 && (
              <ToggleRow
                label={t("referrals.attach.rewardInvitee")}
                hint={formatReward(t, data.invitee_reward_type, data.invitee_reward_amount)}
                checked={rewardInvitee}
                onChange={setRewardInvitee}
                disabled={isSubmitting}
              />
            )}
            {data.past_paid_orders > 0 && (
              <ToggleRow
                label={t("referrals.attach.rewardPast")}
                hint={t("referrals.attach.rewardPastHint", { count: data.past_paid_orders })}
                checked={rewardPast}
                onChange={setRewardPast}
                disabled={isSubmitting}
              />
            )}
          </DialogCard>
        )}
        {data && !rewardPast && <p className="px-1 text-xs text-muted-foreground">{t("referrals.attach.futureOnly")}</p>}
      </div>
      <div className={`${GLASS_DIALOG_FOOTER_CLASS} shrink-0 justify-end`}>
        <Button variant="glass" onClick={close}>
          {t("common.cancel")}
        </Button>
        <Button
          variant="glassAccent"
          disabled={!data || (hasReferrer && !reassign) || isSubmitting}
          onClick={() => void handleAttach()}
        >
          {t("referrals.attach.confirm")}
        </Button>
      </div>
    </>
  );
}
