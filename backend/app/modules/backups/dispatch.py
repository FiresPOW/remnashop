from typing import Protocol


class RunBackupDispatch(Protocol):
    async def kiq(self, *, kind: str, run_id: int, upload_to_s3: bool = False) -> object: ...


class RestoreS3Dispatch(Protocol):
    async def kiq(self, *, restore_id: str, key: str, etag: str) -> object: ...
