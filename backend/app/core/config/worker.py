from app.core.config.base import BaseConfig


class WorkerConfig(BaseConfig, env_prefix="WORKER_"):
    # the entrypoint passes the same variable to taskiq's --max-async-tasks
    max_async_tasks: int = 25
