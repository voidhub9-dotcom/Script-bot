"""Per-game monitor thresholds.

Defaults suit a normal round; a game that starts slowly can raise its stall
threshold or respawn grace without touching code. Values are clamped to sane
ranges so a bad input cannot disable recovery or make it fire instantly.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

FILE = "monitor-settings.json"

DEFAULTS: dict[str, float] = {
    "stall_checks": 5,      # consecutive flat samples before acting
    "alert_cooldown": 600,  # seconds between alerts of the same kind
    "dead_grace": 60,       # seconds to let Roblox respawn before escalating
    "max_nudges": 3,        # jump-and-step attempts while stationary
}

LIMITS: dict[str, tuple[float, float]] = {
    "stall_checks": (1, 60),
    "alert_cooldown": (0, 86400),
    "dead_grace": (0, 900),
    "max_nudges": (0, 10),
}


def _path(data_dir: str) -> Path:
    return Path(data_dir) / FILE


def load_all(data_dir: str) -> dict:
    try:
        raw = json.loads(_path(data_dir).read_text())
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def settings_for(data_dir: str, place_id: int) -> dict:
    """Defaults overridden by this game's stored values (clamped)."""
    merged = dict(DEFAULTS)
    stored = load_all(data_dir).get(str(int(place_id or 0)))
    if isinstance(stored, dict):
        for name, (low, high) in LIMITS.items():
            value = stored.get(name)
            if isinstance(value, (int, float)) and low <= value <= high:
                merged[name] = value
    return merged


def is_custom(data_dir: str, place_id: int) -> bool:
    """True when this game has stored overrides rather than plain defaults."""
    return str(int(place_id or 0)) in load_all(data_dir)


def reset(data_dir: str, place_id: int) -> dict:
    """Drop this game's overrides so it falls back to the shared defaults."""
    everything = load_all(data_dir)
    everything.pop(str(int(place_id or 0)), None)
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(everything, indent=2, sort_keys=True))
    os.replace(temporary, path)
    return settings_for(data_dir, place_id)


def update(data_dir: str, place_id: int, **changes: float | None) -> dict:
    """Persist selected overrides for one game and return the effective settings."""
    everything = load_all(data_dir)
    key = str(int(place_id or 0))
    current = dict(DEFAULTS)
    stored = everything.get(key)
    if isinstance(stored, dict):
        current.update({k: v for k, v in stored.items() if k in LIMITS})
    for name, value in changes.items():
        if value is None or name not in LIMITS:
            continue
        low, high = LIMITS[name]
        current[name] = max(low, min(high, value))
    everything[key] = current
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(everything, indent=2, sort_keys=True))
    os.replace(temporary, path)
    return settings_for(data_dir, place_id)
