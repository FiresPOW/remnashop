from typing import cast

from dishka import Provider, Scope, provide, provide_all

from app.modules.backups.dispatch import RestoreS3Dispatch, RunBackupDispatch
from app.modules.backups.repository import BackupRepository
from app.modules.backups.restore_store import RestoreStore
from app.modules.backups.tasks import restore_s3_task, run_backup_task
from app.modules.backups.usecases import (
    CancelBackupRunUseCase,
    CreateBackupRunUseCase,
    CreateS3BackupRunsUseCase,
    DeleteBackupRunUseCase,
    DownloadBackupRunUseCase,
    GetBackupRestoreStatusUseCase,
    GetBackupRunUseCase,
    GetBackupSettingsUseCase,
    GetBackupStatsUseCase,
    ListBackupRunsUseCase,
    ListS3BackupsUseCase,
    RecoverMediaCutoverUseCase,
    ResetBackupSettingsUseCase,
    RunBackupUseCase,
    RunS3RestoreUseCase,
    RunScheduledBackupUseCase,
    StartS3RestoreUseCase,
    TestS3ConnectionUseCase,
    UpdateBackupSettingsUseCase,
)


class BackupsProvider(Provider):
    scope = Scope.REQUEST

    backup_repository = provide(BackupRepository)
    restore_store = provide(RestoreStore, scope=Scope.APP)
    use_cases = provide_all(
        GetBackupSettingsUseCase,
        GetBackupStatsUseCase,
        UpdateBackupSettingsUseCase,
        ResetBackupSettingsUseCase,
        CreateBackupRunUseCase,
        CreateS3BackupRunsUseCase,
        ListBackupRunsUseCase,
        ListS3BackupsUseCase,
        GetBackupRestoreStatusUseCase,
        GetBackupRunUseCase,
        DownloadBackupRunUseCase,
        CancelBackupRunUseCase,
        DeleteBackupRunUseCase,
        RunBackupUseCase,
        RunS3RestoreUseCase,
        RecoverMediaCutoverUseCase,
        RunScheduledBackupUseCase,
        StartS3RestoreUseCase,
        TestS3ConnectionUseCase,
    )

    @provide(scope=Scope.APP)
    def run_backup_dispatch(self) -> RunBackupDispatch:
        return cast(RunBackupDispatch, run_backup_task)

    @provide(scope=Scope.APP)
    def restore_s3_dispatch(self) -> RestoreS3Dispatch:
        return cast(RestoreS3Dispatch, restore_s3_task)


def get_backups_providers() -> list[Provider]:
    return [BackupsProvider()]
