"""Read-only operator-facing status for JoinKeeper / executor handoff.

The panel's selected place is desired state, not proof of client arrival.
The heartbeat is only fresh for a bounded period. This module deliberately
never contacts an LLM, launches Roblox, or modifies the selection.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def describe(selected: dict[str, Any] | None, presence: dict[str, Any] | None, *,
             now: datetime | None = None, freshness_seconds: float = 90.0) -> tuple[str, bool]:
    if not selected:
        return "No game selected yet. Use Set game or /switchgame.", False
    target = int(selected.get("placeId") or 0)
    if target <= 0:
        return "Invalid requested place ID. Select a valid game.", False
    place = f"`{target}`"
    if not presence:
        return f"Requested place: {place}\nExecutor status: no bridge heartbeat yet.\nNo AI request should start until connected.", False
    observed = presence.get("observedPlaceIds") or []
    observed_ids = sorted({int(p) for p in observed if str(p).isdigit() and int(p) > 0})
    current = ", ".join(f"`{p}`" for p in observed_ids) or "none connected"
    at = presence.get("observedAt")
    try:
        stamp = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age = ((now or datetime.now(timezone.utc)) - stamp).total_seconds()
        fresh = -10 <= age <= freshness_seconds
    except (TypeError, ValueError, OverflowError):
        fresh = False
    same_request = str(presence.get("requestId") or "") == str(selected.get("requestId") or "")
    universe_match = bool(presence.get("universeMatch"))
    matched = (fresh and same_request and bool(presence.get("connected"))
               and (target in observed_ids or universe_match))
    if matched:
        status = ("Connected — correct game confirmed" if target in observed_ids
                  else "Connected — same game, executor is in its gameplay place")
    elif not fresh:
        status = "Bridge heartbeat missing or stale"
    elif not same_request:
        status = "Bridge is reporting an older game request"
    else:
        status = "Waiting for UGPhone to switch games"
    return (f"Requested place: {place}\nExecutor currently observed: {current}\n"
            f"Status: **{status}**\n"
            + ("Ready for verification." if matched else
               "The bot should not spend AI credits before the requested game connects.")), matched
