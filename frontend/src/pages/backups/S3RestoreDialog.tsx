import { Check, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { DEFAULT_PAGE_SIZE, getS3RestoreStatus, listS3Backups, startS3Restore } from "@entities/backups/api";
import type { BackupKind, BackupRestoreJob, S3BackupObject } from "@entities/backups/api";
import { BACKUP_KINDS, KIND_ICON } from "@pages/backups/kinds";
import { ApiError, getErrorMessage } from "@shared/api/http";
import { formatBytes } from "@shared/lib/format";
import { formatDateTime } from "@shared/lib/relative-time";
import { useAsyncResource } from "@shared/lib/use-async-resource";
import { Button } from "@shared/ui/Button";
import { GLASS_DIALOG_FOOTER_CLASS } from "@shared/ui/classes";
import { ConfirmDialog } from "@shared/ui/ConfirmDialog";
import { AnimatedHeight } from "@shared/ui/glass/AnimatedHeight";
import { DialogHeader } from "@shared/ui/glass/DialogHeader";
import { EmptyState, ErrorState } from "@shared/ui/glass/EmptyState";
import { IconCircle } from "@shared/ui/glass/IconCircle";
import { ListRow } from "@shared/ui/ListRow";
import { LoadMoreButton } from "@shared/ui/LoadMoreButton";
import { Modal } from "@shared/ui/Modal";
import { PillTabs } from "@shared/ui/PillTabs";
import { Spinner } from "@shared/ui/Spinner";

const STATUS_INTERVAL_MS = 2500;

export function S3RestoreDialog({ onClose }: { onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const [kind, setKind] = useState<BackupKind>("DATABASE");
  const [selected, setSelected] = useState<S3BackupObject | null>(null);
  const [limit, setLimit] = useState(DEFAULT_PAGE_SIZE);
  const [confirming, setConfirming] = useState(false);
  const [starting, setStarting] = useState(false);
  const [job, setJob] = useState<BackupRestoreJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  // the other kind's list stays until this one arrives: the dialog keeps its height
  const [objects, reloadObjects] = useAsyncResource(
    (signal) => listS3Backups(kind, signal).then((list) => ({ kind, items: list.items })),
    { deps: [kind], keepData: true },
  );
  const watching = job?.status === "PENDING" || job?.status === "RUNNING";
  const jobId = job?.id;

  useEffect(() => {
    if (!jobId || !watching) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const status = await getS3RestoreStatus(jobId, controller.signal);
        if (controller.signal.aborted) return;
        setJob(status);
        if (status.status === "COMPLETED" || status.status === "FAILED") return;
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setJob(null);
          setError(getErrorMessage(error, t("apiErrors.BACKUP_RESTORE_NOT_FOUND")));
          return;
        }
      }
      timer = setTimeout(() => void poll(), STATUS_INTERVAL_MS);
    };
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [jobId, watching, t]);

  const start = async () => {
    if (!selected || starting || watching) return;
    setConfirming(false);
    setStarting(true);
    setError(null);
    try {
      setJob(await startS3Restore({ kind, key: selected.key, etag: selected.etag }));
    } catch (error) {
      setError(getErrorMessage(error, t("backups.restore.startError")));
    } finally {
      setStarting(false);
    }
  };
  const busy = starting || watching;
  const complete = job?.status === "COMPLETED";
  const items = objects.kind === "ready" ? objects.data.items : [];
  const listedKind = objects.kind === "ready" ? objects.data.kind : kind;
  const stale = listedKind !== kind;
  const close = () => {
    if (complete && job.kind === "DATABASE") window.location.reload();
    else onClose();
  };

  return (
    <Modal onClose={close} size="lg" scrollable dismissable={!busy}>
      <DialogHeader icon={RotateCcw} title={t("backups.restore.title")} closable={!busy} />
      {job ? (
        <div className="space-y-2 p-4 text-sm leading-relaxed text-foreground/80">
          <p>{t(`backups.restore.status.${job.status}`)}</p>
          {job.error && <p className="break-words text-error">{job.error}</p>}
          {complete && job.kind === "DATABASE" && <p>{t("backups.restore.signInAgain")}</p>}
        </div>
      ) : (
        <>
          <div className="px-4 pt-4">
            <PillTabs
              items={BACKUP_KINDS.map((value) => ({ key: value, label: t(`backups.kind.${value}`) }))}
              activeKey={kind}
              onSelect={(value) => {
                setSelected(null);
                setError(null);
                setLimit(DEFAULT_PAGE_SIZE);
                setKind(value);
              }}
              disabled={starting}
            />
          </div>
          <div className="min-h-32 flex-1 overflow-y-auto p-4">
            <AnimatedHeight>
              <div className="space-y-2">
                {objects.kind === "loading" && <Spinner size="card" />}
                {objects.kind === "error" && (
                  <>
                    <ErrorState text={t("backups.restore.listError")} />
                    <Button variant="glass" onClick={reloadObjects}>{t("errors.retry")}</Button>
                  </>
                )}
                {objects.kind === "ready" && items.length === 0 && <EmptyState text={t("backups.restore.empty")} />}
                {items.slice(0, limit).map((item) => {
                  const isSelected = selected?.key === item.key;
                  return (
                    <ListRow
                      key={item.key}
                      selected={isSelected}
                      disabled={starting || stale}
                      onClick={() => setSelected(item)}
                      className={`flex min-w-0 items-center gap-3 transition-opacity ${stale ? "opacity-50" : ""}`}
                    >
                      <IconCircle icon={KIND_ICON[listedKind]} />
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-medium">
                          {formatDateTime(item.modified_at, i18n.language)} · {formatBytes(item.size_bytes, i18n.language)}
                        </span>
                        <span className="block truncate font-mono text-xs text-muted-foreground">{item.key.split("/").at(-1)}</span>
                      </span>
                      {isSelected && <Check size={18} className="shrink-0 text-primary" />}
                    </ListRow>
                  );
                })}
                {items.length > limit && (
                  <LoadMoreButton onClick={() => setLimit((value) => value + DEFAULT_PAGE_SIZE)}
                    isLoading={false} shown={limit} total={items.length} />
                )}
                {error && <p className="break-words text-sm text-error">{error}</p>}
              </div>
            </AnimatedHeight>
          </div>
        </>
      )}
      <div className={`${GLASS_DIALOG_FOOTER_CLASS} shrink-0 justify-end`}>
        {job && !watching && <Button variant="glass" onClick={close}>{t("backups.restore.close")}</Button>}
        {!job && <Button variant="glass" onClick={close} disabled={starting}>{t("common.cancel")}</Button>}
        {!job && (
          <Button variant="glassDanger" icon={RotateCcw} disabled={!selected} isLoading={starting}
            onClick={() => setConfirming(true)}>
            {t("backups.restore.action")}
          </Button>
        )}
      </div>
      {confirming && selected && (
        <ConfirmDialog
          title={t("backups.restore.confirmTitle")}
          message={t(kind === "DATABASE" ? "backups.restore.confirmDatabase" : "backups.restore.confirmAssets")}
          confirmLabel={t("backups.restore.action")}
          cancelLabel={t("common.cancel")}
          danger
          onConfirm={() => void start()}
          onCancel={() => setConfirming(false)}
        >
          <p className="break-all text-xs text-muted-foreground">{selected.key.split("/").at(-1)}</p>
        </ConfirmDialog>
      )}
    </Modal>
  );
}
