import type { ParseKeys } from "i18next";
import { Undo2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { RefundPreview, TransactionItem } from "@entities/transactions/api";
import { formatMoney } from "@shared/lib/format";
import { Modal } from "@shared/ui/Modal";
import { GLASS_DIALOG_FOOTER_CLASS } from "@shared/ui/classes";
import { useModalClose } from "@shared/ui/modal-hooks";
import { Button } from "@shared/ui/Button";
import { DialogHeader } from "@shared/ui/glass/DialogHeader";
import { Switch } from "@shared/ui/glass/Switch";

interface RefundDialogProps {
  order: TransactionItem;
  preview: RefundPreview;
  onConfirm: (rollbackSubscription: boolean) => void;
  onCancel: () => void;
}

export function RefundDialog(props: RefundDialogProps) {
  return (
    <Modal onClose={props.onCancel} size="sm">
      <RefundDialogBody {...props} />
    </Modal>
  );
}

function RefundDialogBody({ order, preview, onConfirm }: RefundDialogProps) {
  const { t, i18n } = useTranslation();
  const close = useModalClose();
  const [rollbackOn, setRollbackOn] = useState(false);
  const { rollback } = preview;
  const hint = "text-xs text-muted-foreground";

  return (
    <>
      <DialogHeader icon={Undo2} danger title={t("transactions.refund.title")} />

      <div className="flex flex-col gap-3 p-4 text-sm leading-relaxed text-foreground/80">
        {!preview.refundable ? (
          <p>{t(`transactions.refund.notRefundable.${preview.reason}` as ParseKeys)}</p>
        ) : (
          <>
            <div className="flex flex-col gap-1">
              <p>
                {t("transactions.refund.amount", {
                  amount: formatMoney(order.final_price, order.currency, i18n.language, true),
                })}
              </p>
              {order.gateway_type === "YOOKASSA" && <p className={hint}>{t("transactions.refund.yookassaFee")}</p>}
            </div>
            {rollback && (
              <div className="flex items-center justify-between gap-3">
                <div className="flex min-w-0 flex-col gap-1">
                  <span>{t("transactions.refund.rollbackLabel")}</span>
                  {!rollback.available && rollback.blocked_reason && (
                    <p className={hint}>{t(`transactions.refund.blocked.${rollback.blocked_reason}` as ParseKeys)}</p>
                  )}
                  {rollback.available && (
                    <>
                      <p className={hint}>
                        {order.purchase_type === "RENEW" && order.duration_days === 0
                          ? t("transactions.refund.rollback.RENEW_UNLIMITED")
                          : t(`transactions.refund.rollback.${order.purchase_type}`, { days: order.duration_days })}
                      </p>
                      {order.purchase_type === "CHANGE" && (
                        <p className={hint}>{t("transactions.refund.changeLosesCredits")}</p>
                      )}
                      {rollback.old_term_expired && <p className={hint}>{t("transactions.refund.oldTermExpired")}</p>}
                    </>
                  )}
                </div>
                <Switch checked={rollbackOn} onChange={setRollbackOn} disabled={!rollback.available} />
              </div>
            )}
          </>
        )}
      </div>

      <div className={`${GLASS_DIALOG_FOOTER_CLASS} shrink-0 justify-end`}>
        <Button variant="glass" type="button" onClick={close}>
          {t("common.cancel")}
        </Button>
        {preview.refundable && (
          <Button variant="glassDanger" onClick={() => onConfirm(rollbackOn)}>
            {t("transactions.refund.confirm")}
          </Button>
        )}
      </div>
    </>
  );
}
