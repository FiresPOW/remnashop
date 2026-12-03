from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.modules.backups.dto import BackupSettingsDto, S3ConnectionSettingsDto


def validate_s3_keys(data: S3ConnectionSettingsDto) -> None:
    for key in (data.s3_access_key, data.s3_secret_key):
        if key is not None and (not key.strip() or len(key) > 1024):
            raise ValidationError(
                "S3 credentials are invalid", code=ErrorCode.BACKUP_S3_CONFIGURATION_INCOMPLETE
            )


def require_s3_connection(settings: BackupSettingsDto) -> None:
    if not settings.is_s3_configured:
        raise ValidationError(
            "S3 connection settings and credentials are required",
            code=ErrorCode.BACKUP_S3_CONFIGURATION_INCOMPLETE,
        )


def require_keys_for_new_endpoint(saved: BackupSettingsDto, data: S3ConnectionSettingsDto) -> None:
    # the saved keys sign requests only to the endpoint they were saved for
    if (
        data.s3_endpoint is not None
        and data.s3_endpoint != saved.s3_endpoint
        and (saved.s3_access_key or saved.s3_secret_key)
        and (data.s3_access_key is None or data.s3_secret_key is None)
    ):
        raise ValidationError(
            "Enter the S3 keys again for a new endpoint", code=ErrorCode.BACKUP_S3_KEYS_REQUIRED
        )
