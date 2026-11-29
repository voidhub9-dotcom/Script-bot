"""One pinned status message per game channel, kept current by the monitor."""
from __future__ import annotations

import json
import os
from pathlib import Path

FILE = "monitor-status.json"

ICONS = {"playing": "🟢", "dead": "💀", "lobby": "🏠", "stalled": "📉", "offline": "🔌"}


def _path(data_dir: str) -> Path:
    return Path(data_dir) / FILE


def load(data_dir: str) -> dict:
    try:
        raw = json.loads(_path(data_dir).read_text())
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save(data_dir: str, channel_id: int, message_id: int) -> None:
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"channelId": int(channel_id),
                                     "messageId": int(message_id)}, indent=2, sort_keys=True))
    os.replace(temporary, path)


def render(lobby: int, state: dict) -> str:
    """Markdown body for the pinned message; always under Discord's 2000 chars."""
    state = state or {}
    phase = str(state.get("phase") or "unknown")
    place = int(state.get("place") or 0)
    head = f"{ICONS.get(phase, '⚪')} **{phase.title()}**"
    head += f" · place {place}" if place else " · no client connected"
    lines = [head]
    if place:
        lines.append(
            f"Health {state.get('health')} · moving {'yes' if state.get('moving') else 'no'} · "
            f"still {int(state.get('still') or 0)}/{state.get('stall_limit', '?')} · "
            f"nudges {int(state.get('nudges') or 0)}/{state.get('max_nudges', '?')} · "
            f"stalled {int(state.get('stalled') or 0)}"
        )
        counters = state.get("counters") or {}
        if isinstance(counters, dict) and counters:
            lines.append("Counters: " + ", ".join(f"{k}={v}" for k, v in sorted(counters.items())))
    stamp = state.get("updated")
    when = f" · updated <t:{int(stamp)}:R>" if stamp else ""
    lines.append(f"Last decision: **{state.get('last_action') or 'none'}**{when}")
    return "\n".join(lines)[:1990]
