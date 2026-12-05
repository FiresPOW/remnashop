import { UserMinus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { detachInvitedUser, getDetachInvitedPreview } from "@entities/referrals/api";
import { formatReward } from "@features/user-referrals/format";
import { ToggleRow } from "@features/user-referrals/ToggleRow";
import { ApiError, getErrorMessage } from "@shared/api/http";
import { toast } from "@shared/lib/toast";
import { useAsyncResource } from "@shared/lib/use-async-resource";
import { GLASS_DIALOG_FOOTER_CLASS } from "@shared/ui/classes";
import { Button } from "@shared/ui/Button";
import { DialogHeader } from "@shared/ui/glass/DialogHeader";
import { DialogCard } from "@shared/ui/glass/DialogCard";
import { ErrorState } from "@shared/ui/glass/EmptyState";
import { Modal } from "@shared/ui/Modal";
import { useModalClose } from "@shared/ui/modal-hooks";
import { Spinner } from "@shared/ui/Spinner";

interface DetachInvitedDialogProps {
  userId: number;
  invitee: { id: number; name: string };
  onDetached: () => void;
  onClose: () => void;
}

export function DetachInvitedDialog(props: DetachInvitedDialogProps) {
  return (
    <Modal onClose={props.onClose} size="sm">
      <DetachInvitedBody {...props} />
    </Modal>
  );
}

function DetachInvitedBody({ userId, invitee, onDetached }: DetachInvitedDialogProps) {
  const { t } = useTranslation();
  const close = useModalClose();
  const [reverse, setReverse] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // a refusal (no longer theirs) is shown in place of the choice
  const [preview] = useAsyncResource((signal) =>
    getDetachInvitedPreview(userId, invitee.id, signal).catch((err: unknown) => {
      if (err instanceof ApiError) return getErrorMessage(err, t("referrals.detach.error"));
      throw err;
    }),
  );
  const data = preview.kind === "ready" && typeof preview.data !== "string" ? preview.data : null;
  const rewards = data
    ? [
        ...(data.bonus_days > 0 ? [formatReward(t, "EXTRA_DAYS", data.bonus_days)] : []),
        ...(Number(data.points) > 0 ? [formatReward(t, "POINTS", data.points)] : []),
      ]
    : [];

  const handleDetach = async () => {
    setIsSubmitting(true);
    try {
      await detachInvitedUser(userId, invitee.id, reverse);
      toast.success(t("referrals.detach.done"));
      onDetached();
      close();
    } catch (err) {
      toast.error(getErrorMessage(err, t("referrals.detach.error")));
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <DialogHeader icon={UserMinus} danger title={t("referrals.detach.title")} />
      <div className="flex flex-col gap-3 p-4 text-sm leading-relaxed text-foreground/80">
        {preview.kind === "loading" && <Spinner size="card" />}
        {preview.kind === "error" && <ErrorState text={t("common.errors.generic")} />}
        {preview.kind === "ready" && typeof preview.data === "string" && <ErrorState text={preview.data} />}
        {data && (
          <>
            <p>{t("referrals.detach.text", { name: invitee.name, id: invitee.id })}</p>
            {rewards.length > 0 && (
              <DialogCard variant="form">
                <ToggleRow
                  label={t("referrals.detach.reverse")}
                  hint={t("referrals.detach.reverseHint", { rewards: rewards.join(", ") })}
                  checked={reverse}
                  onChange={setReverse}
                  disabled={isSubmitting}
                />
              </DialogCard>
            )}
          </>
        )}
      </div>
      <div className={`${GLASS_DIALOG_FOOTER_CLASS} shrink-0 justify-end`}>
        <Button variant="glass" onClick={close}>
          {t("common.cancel")}
        </Button>
        <Button variant="glassDanger" disabled={!data || isSubmitting} onClick={() => void handleDetach()}>
          {t("referrals.detach.confirm")}
        </Button>
      </div>
    </>
  );
}
