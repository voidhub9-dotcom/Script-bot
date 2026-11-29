"""Rotating log of monitor decisions and operator button presses.

One JSON object per line, capped in size and rotated once, so a stuck or stalled
episode can be reconstructed from the samples that preceded it. Logging is
strictly best effort: a failed write never interrupts the monitor.
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

FILE = "monitor-log.jsonl"
BACKUP = "monitor-log.1.jsonl"
MAX_BYTES = 512 * 1024


def _path(data_dir: str) -> Path:
    return Path(data_dir) / FILE


def _backup(data_dir: str) -> Path:
    return Path(data_dir) / BACKUP


def record(data_dir: str, event: dict) -> None:
    """Append one event, rotating the file once it exceeds MAX_BYTES."""
    try:
        path = _path(data_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        payload.update(event or {})
        if path.exists() and path.stat().st_size >= MAX_BYTES:
            try:
                os.replace(path, _backup(data_dir))
            except OSError:
                pass
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, default=str) + "\n")
    except (OSError, TypeError, ValueError):
        return


def tail(data_dir: str, limit: int = 5) -> list[dict]:
    """Return the most recent entries, newest last; unreadable lines are skipped."""
    try:
        text = _path(data_dir).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    wanted = max(1, min(50, limit))
    entries: list[dict] = []
    for line in text.splitlines()[-wanted:]:
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    return entries


def size(data_dir: str) -> int:
    try:
        return _path(data_dir).stat().st_size
    except OSError:
        return 0
