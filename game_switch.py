"""Race-safe, model-cost-free wait for JoinKeeper game selection.

Only a live MCP executor report can confirm that a switch succeeded.
Discord messages and Android startActivity() return values are NOT proofs.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any


class SwitchTimeout(RuntimeError):
    """The requested game never acquired a connected executor."""


class SwitchSuperseded(RuntimeError):
    """Another explicit operator request replaced this game's selection."""


async def wait_for_switch(
    target: int,
    request_id: str,
    get_selection: Callable[[], dict[str, Any] | None],
    get_places: Callable[[], Awaitable[set[int]]],
    *,
    timeout: float = 180.0,
    interval: float = 5.0,
    on_stage: Callable[[str], Awaitable[None]] | None = None,
    on_retry: Callable[[int], Awaitable[tuple[bool, str]]] | None = None,
    retry_after: float = 90.0,
    same_game: Callable[[int], Awaitable[bool]] | None = None,
) -> None:
    """Block new AI requests until the executor is confirmed in ``target``.

    A different request ID aborts the old task even if the new request is for
    the same game. This prevents stale jobs from grabbing a newer selection.
    """
    target = int(target)
    if target <= 0 or not request_id:
        raise ValueError("valid target and selection request_id required")
    interval = max(0.01, float(interval))
    start_at = time.monotonic()
    deadline = start_at + max(0.01, float(timeout))
    retried = False
    last_update = 0.0
    last_places: set[int] | None = None
    def check_selection() -> None:
        current = get_selection() or {}
        try:
            valid = (current.get("requestId") == request_id
                     and int(current.get("placeId") or 0) == target)
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise SwitchSuperseded("Another game was selected while this switch was pending")

    async def bounded(awaitable):
        remaining = deadline - time.monotonic()
        return await asyncio.wait_for(awaitable, timeout=max(0, remaining))

    try:
        while True:
            check_selection()
            places = await bounded(get_places())
            check_selection()  # Selection can change DURING the executor request.
            if target in places:
                if on_stage:
                    await bounded(on_stage(f"UGPhone connected to requested place {target}. Continuing."))
                    check_selection()
                return
            # A queue can move the client from a lobby place into that same
            # game's gameplay place. Accept only an explicitly verified
            # same-universe match; everything else keeps timing out.
            if same_game is not None and places:
                for candidate in sorted(places):
                    try:
                        related = await bounded(same_game(candidate))
                    except (OSError, asyncio.TimeoutError):
                        related = False
                    check_selection()  # Selection can change during the lookup.
                    if related:
                        if on_stage:
                            await bounded(on_stage(
                                f"UGPhone is in place {candidate}, the same game universe as "
                                f"{target}. Continuing."))
                            check_selection()
                        return
            now = time.monotonic()
            if on_stage and (places != last_places or now - last_update >= 18.0):
                location = (", ".join(map(str, sorted(places))) if places else "no executor connected")
                await bounded(on_stage(f"Waiting for UGPhone to join place {target}; current: {location}. No AI credits spent yet."))
                check_selection()
                last_update = now
                last_places = set(places)
            if on_retry and not retried and now - start_at >= retry_after:
                check_selection()
                retried = True
                ok, message = await bounded(on_retry(target))
                check_selection()
                if on_stage:
                    await bounded(on_stage("Device recovery: " + message))
                    check_selection()
            if time.monotonic() >= deadline:
                raise asyncio.TimeoutError
            await asyncio.sleep(min(interval, max(0, deadline - time.monotonic())))
    except asyncio.TimeoutError as exc:
        raise SwitchTimeout(
            f"UGPhone did not confirm place {target} within {timeout:.0f}s. "
            "Executor/Android check timed out. No model request was made."
        ) from exc
