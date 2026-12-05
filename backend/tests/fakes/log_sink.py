import sys
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from loguru import Message


def _write_to_current_stderr(message: "Message") -> None:
    sys.stderr.write(message)


def restore_stderr_sink() -> None:
    """Back to one stderr sink, looked up per message: a test's capture stream closes after it."""
    logger.remove()
    logger.add(_write_to_current_stderr)
