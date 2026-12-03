import { Cloud, Play, Power, RotateCcw } from "lucide-react";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { createS3BackupRuns, testS3Connection } from "@entities/backups/api";
import type { BackupKind, BackupRun, BackupSettings, UpdateBackupSettingsRequest } from "@entities/backups/api";
import { usePermissions } from "@entities/user/use-current-user";
import { BackupKindPicker } from "@pages/backups/BackupKindPicker";
import { S3RestoreDialog } from "@pages/backups/S3RestoreDialog";
import { s3ConnectionFromDraft, s3DraftFromSettings } from "@pages/backups/s3-settings";
import type { S3Draft } from "@pages/backups/s3-settings";
import { ApiError, getErrorMessage } from "@shared/api/http";
import { allValues } from "@shared/lib/all-values";
import { toast } from "@shared/lib/toast";
import { Button } from "@shared/ui/Button";
import { Field } from "@shared/ui/glass/Field";
import { Input, PasswordInput } from "@shared/ui/glass/Input";
import { Row } from "@shared/ui/glass/Row";
import { Section, SectionFields, SectionRows } from "@shared/ui/glass/Section";
import { Switch } from "@shared/ui/glass/Switch";
import { PillTabs } from "@shared/ui/PillTabs";
import { SaveFooter } from "@shared/ui/SaveFooter";

const STYLES = allValues<BackupSettings["s3_addressing_style"]>()(["virtual", "path"]);
const KIND_FIELDS = { DATABASE: "s3_database", ASSETS: "s3_assets" } as const;
const FEEDBACK_COLOR = { success: "text-success", warning: "text-warning", error: "text-error" } as const;

export function S3SettingsCard({
  saved,
  visible,
  busy,
  saving,
  onSave,
  onRunStarted,
}: {
  saved: BackupSettings;
  visible: boolean;
  busy: boolean;
  saving: boolean;
  onSave: (patch: UpdateBackupSettingsRequest) => Promise<boolean>;
  onRunStarted: (run: BackupRun) => void;
}) {
  const { t } = useTranslation();
  const permissions = usePermissions();
  const canManage = permissions.includes("BACKUPS_SETTINGS_MANAGE");
  const canTest = canManage && permissions.includes("BACKUPS_S3_CONNECTION_TEST");
  const canRun = permissions.includes("BACKUPS_RUN_S3_CREATE");
  const canRestore = permissions.includes("BACKUPS_RESTORE");
  const [draft, setDraft] = useState<S3Draft | null>(null);
  const [restoreOpen, setRestoreOpen] = useState(false);
  const [action, setAction] = useState<"test" | "run" | null>(null);
  const [feedback, setFeedback] = useState<{ tone: keyof typeof FEEDBACK_COLOR; text: string } | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  if (!visible) return null;

  const original = s3DraftFromSettings(saved);
  const values = draft ?? original;
  const change = (patch: Partial<S3Draft>) => setDraft((previous) => ({ ...(previous ?? original), ...patch }));
  const changeConnection = (patch: Partial<S3Draft>) => {
    setFeedback(null);
    change(patch);
  };
  const actionsBusy = busy || action !== null;
  const disabled = !canManage || actionsBusy;
  const selected: BackupKind[] = [];
  if (values.s3_database) selected.push("DATABASE");
  if (values.s3_assets) selected.push("ASSETS");
  const missingKind = values.s3_enabled && selected.length === 0;
  const dirty = values.s3_enabled !== original.s3_enabled ||
    (values.s3_enabled && JSON.stringify(values) !== JSON.stringify(original));
  const savedConnection = saved.is_s3_access_key_configured && saved.is_s3_secret_key_configured &&
    Boolean(saved.s3_endpoint && saved.s3_bucket && saved.s3_region);
  const savedForRun = saved.s3_enabled && savedConnection;
  const savedKey = t("backups.s3.savedKey");

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    if (disabled || !dirty || missingKind) return;

    const patch = values.s3_enabled ? {
      ...s3ConnectionFromDraft(values),
      s3_enabled: true,
      s3_database: values.s3_database,
      s3_assets: values.s3_assets,
    } : { s3_enabled: false };
    if (await onSave(patch)) setDraft(null);
  };

  const handleTest = async () => {
    if (disabled || !formRef.current?.reportValidity()) return;
    setAction("test");
    setFeedback(null);
    try {
      const result = await testS3Connection(s3ConnectionFromDraft(values));
      if (!result.ok) {
        setFeedback({ tone: "error", text: t("backups.s3.testFailedReason", { reason: result.error }) });
      } else if (result.cleanup_error) {
        setFeedback({ tone: "warning", text: t("backups.s3.testCleanupFailed", { reason: result.cleanup_error }) });
      } else {
        setFeedback({ tone: "success", text: t("backups.s3.testSuccess") });
      }
    } catch (error) {
      const reason = error instanceof ApiError && error.status === 422
        ? error.message
        : getErrorMessage(error, t("backups.s3.testFailed"));
      setFeedback({ tone: "error", text: reason });
    } finally {
      setAction(null);
    }
  };

  const handleRun = async () => {
    if (!canRun || !savedForRun || dirty || missingKind || actionsBusy) return;
    setAction("run");
    try {
      const result = await createS3BackupRuns();
      result.items.forEach(onRunStarted);
      toast.success(t("backups.s3.runStarted"));
    } catch (error) {
      toast.error(getErrorMessage(error, t("backups.s3.runFailed")));
    } finally {
      setAction(null);
    }
  };

  return (
    <form ref={formRef} onSubmit={(event) => void handleSave(event)}>
      <Section
        icon={Cloud}
        title={t("backups.s3.title")}
        aside={canRestore && (
          <Button variant="secondary" icon={RotateCcw} disabled={!savedConnection || actionsBusy}
            onClick={() => setRestoreOpen(true)}>
            {t("backups.restore.action")}
          </Button>
        )}
        footer={canManage && <SaveFooter dirty={dirty} saving={saving} disabled={disabled || missingKind} />}
      >
        <SectionRows>
          <Row icon={Power} label={t("backups.s3.enabled")}>
            <Switch
              checked={values.s3_enabled}
              onChange={(s3_enabled) => change({ s3_enabled })}
              disabled={disabled}
            />
          </Row>
        </SectionRows>
        {values.s3_enabled && (
          <SectionFields>
            <fieldset disabled={disabled} className="grid min-w-0 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label={t("backups.s3.addressingStyle")}>
                <PillTabs
                  items={STYLES.map((style) => ({ key: style, label: t(`backups.s3.${style}`) }))}
                  activeKey={values.s3_addressing_style}
                  onSelect={(style) => changeConnection({ s3_addressing_style: style })}
                  disabled={disabled}
                />
              </Field>
              <Field label={t("backups.s3.endpoint")} htmlFor="s3-endpoint" required>
                <Input
                  id="s3-endpoint"
                  type="url"
                  maxLength={2048}
                  value={values.s3_endpoint}
                  onChange={(event) => changeConnection({ s3_endpoint: event.target.value })}
                />
              </Field>
              <Field label={t("backups.s3.bucket")} htmlFor="s3-bucket" required>
                <Input
                  id="s3-bucket"
                  maxLength={63}
                  value={values.s3_bucket}
                  onChange={(event) => changeConnection({ s3_bucket: event.target.value })}
                />
              </Field>
              <Field label={t("backups.s3.region")} htmlFor="s3-region" required>
                <Input
                  id="s3-region"
                  maxLength={64}
                  value={values.s3_region}
                  onChange={(event) => changeConnection({ s3_region: event.target.value })}
                />
              </Field>
              <Field label={t("backups.s3.accessKey")} htmlFor="s3-access-key" required={!saved.is_s3_access_key_configured}>
                <PasswordInput
                  id="s3-access-key"
                  maxLength={1024}
                  autoComplete="new-password"
                  placeholder={saved.is_s3_access_key_configured ? savedKey : undefined}
                  value={values.s3_access_key}
                  onChange={(event) => changeConnection({ s3_access_key: event.target.value })}
                />
              </Field>
              <Field label={t("backups.s3.secretKey")} htmlFor="s3-secret-key" required={!saved.is_s3_secret_key_configured}>
                <PasswordInput
                  id="s3-secret-key"
                  maxLength={1024}
                  autoComplete="new-password"
                  placeholder={saved.is_s3_secret_key_configured ? savedKey : undefined}
                  value={values.s3_secret_key}
                  onChange={(event) => changeConnection({ s3_secret_key: event.target.value })}
                />
              </Field>
            </fieldset>
            <fieldset className="min-w-0">
              <legend className="mb-1.5 text-sm font-medium">{t("backups.s3.content")}</legend>
              <BackupKindPicker
                selected={selected}
                disabled={disabled}
                onSelect={(kind) => change({ [KIND_FIELDS[kind]]: !values[KIND_FIELDS[kind]] })}
              />
            </fieldset>
            {missingKind && <p className="text-xs text-error">{t("apiErrors.BACKUP_S3_CONTENT_REQUIRED")}</p>}
            {(canTest || canRun) && (
              <div className="flex flex-wrap items-center gap-2">
                {canTest && (
                  <Button variant="glass" disabled={disabled} isLoading={action === "test"}
                    onClick={() => void handleTest()}>
                    {t("backups.s3.testConnection")}
                  </Button>
                )}
                {canRun && (
                  <Button variant="glassAccent" icon={Play} isLoading={action === "run"}
                    disabled={actionsBusy || !savedForRun || dirty || missingKind} onClick={() => void handleRun()}>
                    {t("backups.manual.runNow")}
                  </Button>
                )}
                {canRun && (!savedForRun || dirty) && (
                  <span className="text-xs text-muted-foreground">{t("backups.s3.saveBeforeRun")}</span>
                )}
              </div>
            )}
            {feedback && (
              <p className={`break-words text-sm ${FEEDBACK_COLOR[feedback.tone]}`}>{feedback.text}</p>
            )}
          </SectionFields>
        )}
      </Section>
      {restoreOpen && <S3RestoreDialog onClose={() => setRestoreOpen(false)} />}
    </form>
  );
}
