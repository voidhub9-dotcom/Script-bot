"""Fail-closed, process-lifetime single-instance guard for an Oracle Linux VPS.

The supervisor state is a single-writer file, not a distributed database.
Hold an advisory Linux flock for the ENTIRE bot lifetime. No PID-only locks:
those can become stale after SIGKILL or an unclean system reboot.
"""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import stat
from typing import Iterator


class InstanceAlreadyRunning(RuntimeError):
    """The data directory already has an active ScriptBot writer."""


@contextmanager
def single_instance(data_dir: str | os.PathLike[str]) -> Iterator[Path]:
    """Prevent two ScriptBot processes using the same DATA_DIR.

    Lock files may persist after a crash. A released flock is reusable, so
    deleting or editing the file is unnecessary and dangerous while running.
    Linux-only by design; refuse rather than silently dropping the guard.
    """
    try:
        import fcntl
    except ImportError as exc:
        raise RuntimeError("single-instance protection requires Linux/Unix flock") from exc

    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / ".scriptbot-instance.lock"
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, 'O_CLOEXEC'):
        flags |= os.O_CLOEXEC
    if hasattr(os, 'O_NOFOLLOW'):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise RuntimeError("unsafe non-regular ScriptBot instance lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise InstanceAlreadyRunning(
                "another ScriptBot process already holds the DATA_DIR lock; "
                "stop the other service before starting this one"
            ) from exc
        os.ftruncate(fd, 0)
        os.write(fd, f"pid={os.getpid()}\n".encode('ascii'))
        os.fsync(fd)
        yield path
    finally:
        # Closing releases the advisory lock even after Python raises.
        os.close(fd)
