import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  createConnectGuide,
  GUIDE_NAME_MAX_LENGTH,
  isGuideNameValid,
  type ConnectGuideDetail,
} from "@entities/connect-guide/api";
import { getErrorMessage } from "@shared/api/http";
import { toast } from "@shared/lib/toast";
import { Button } from "@shared/ui/Button";
import { GLASS_DIALOG_FOOTER_CLASS } from "@shared/ui/classes";
import { DialogHeader } from "@shared/ui/glass/DialogHeader";
import { Field } from "@shared/ui/glass/Field";
import { Input } from "@shared/ui/glass/Input";
import { Modal } from "@shared/ui/Modal";
import { useModalClose } from "@shared/ui/modal-hooks";

interface CreateGuideDialogProps {
  onCreated: (guide: ConnectGuideDetail) => void;
  onClose: () => void;
}

export function CreateGuideDialog({ onCreated, onClose }: CreateGuideDialogProps) {
  return (
    <Modal onClose={onClose} size="sm">
      <CreateGuideDialogBody onCreated={onCreated} />
    </Modal>
  );
}

function CreateGuideDialogBody({ onCreated }: Pick<CreateGuideDialogProps, "onCreated">) {
  const { t } = useTranslation();
  const close = useModalClose();
  const [name, setName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isValid = isGuideNameValid(name);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    try {
      onCreated(await createConnectGuide({ name: name.trim() }));
      toast.success(t("connectGuide.created"));
      close();
    } catch (err) {
      toast.error(getErrorMessage(err, t("connectGuide.createError")));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <DialogHeader icon={Plus} title={t("connectGuide.createTitle")} />

      <form onSubmit={(event) => void handleSubmit(event)} className="flex min-h-0 flex-1 flex-col">
        <div className="p-4">
          <Field label={t("connectGuide.nameLabel")} htmlFor="create-guide-name" required hint={t("connectGuide.nameHint")}>
            <Input
              id="create-guide-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              aria-invalid={name !== "" && !isValid}
              maxLength={GUIDE_NAME_MAX_LENGTH}
              autoFocus
            />
          </Field>
        </div>
        <div className={`${GLASS_DIALOG_FOOTER_CLASS} shrink-0 justify-end`}>
          <Button variant="glass" onClick={close}>
            {t("common.cancel")}
          </Button>
          <Button variant="glassAccent" type="submit" disabled={!isValid} isLoading={isSubmitting}>
            {t("common.create")}
          </Button>
        </div>
      </form>
    </>
  );
}
