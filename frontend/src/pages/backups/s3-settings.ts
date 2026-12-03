import type { BackupSettings, S3ConnectionSettings } from "@entities/backups/api";

export function s3DraftFromSettings(saved: BackupSettings) {
  return {
    s3_enabled: saved.s3_enabled,
    s3_addressing_style: saved.s3_addressing_style,
    s3_endpoint: saved.s3_endpoint ?? "",
    s3_bucket: saved.s3_bucket ?? "",
    s3_region: saved.s3_region ?? "",
    s3_access_key: "",
    s3_secret_key: "",
    s3_database: saved.s3_database,
    s3_assets: saved.s3_assets,
  };
}

export type S3Draft = ReturnType<typeof s3DraftFromSettings>;

export function s3ConnectionFromDraft(draft: S3Draft): S3ConnectionSettings {
  return {
    s3_addressing_style: draft.s3_addressing_style,
    s3_endpoint: draft.s3_endpoint.trim() || undefined,
    s3_bucket: draft.s3_bucket.trim() || undefined,
    s3_region: draft.s3_region.trim() || undefined,
    s3_access_key: draft.s3_access_key.trim() || undefined,
    s3_secret_key: draft.s3_secret_key.trim() || undefined,
  };
}
