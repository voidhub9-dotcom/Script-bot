from __future__ import annotations

import asyncio
import json
import re
import socket
import time
from dataclasses import dataclass
from typing import Any
import urllib.request
from urllib.parse import quote, urlencode

import aiohttp

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) scriptbot/1.0"

# Successful resolves, keyed by lowercased query. Roblox search endpoints
# rate-limit datacenter IPs hard; never pay for the same answer twice.
_resolve_cache: dict[str, tuple[float, GameRef]] = {}
_RESOLVE_TTL = 6 * 3600


def make_session(total_timeout: int = 60) -> aiohttp.ClientSession:
    """HTTP session for Roblox APIs.

    Forces IPv4: the host's IPv6 route to Roblox API hosts blackholes
    (hangs until timeout) while IPv4 answers instantly.
    """
    return aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=total_timeout),
        connector=aiohttp.TCPConnector(family=socket.AF_INET),
        headers={"User-Agent": UA},
    )


@dataclass
class GameRef:
    place_id: int
    universe_id: int | None = None
    name: str = ""
    creator: str = ""
    playing: int | None = None
    description: str = ""

    def label(self) -> str:
        bits = [self.name or f"place {self.place_id}"]
        if self.creator:
            bits.append(f"by {self.creator}")
        return " ".join(bits)


class RobloxError(RuntimeError):
    pass


# Offline index for the most-requested games: name variants -> identity.
# Roblox search endpoints rate-limit datacenter IPs hard; these resolve
# with zero HTTP. Keys must already be normalized (see _norm).
# Only list entries whose IDs are certain. Extend as needed.
GAMES_INDEX: dict[str, tuple[int, int | None, str]] = {
    "blox fruits": (2753915549, 994732206, "Blox Fruits"),
    "bloxfruits": (2753915549, 994732206, "Blox Fruits"),
    "brookhaven rp": (4924922222, 314654282, "Brookhaven RP"),
    "brookhaven": (4924922222, 314654282, "Brookhaven RP"),
    "adopt me": (920587237, 383310974, "Adopt Me"),
    "break and steal an egg": (
        114326934417838,
        10765288803,
        "Break and Steal an Egg",
    ),
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _query_variants(text: str) -> list[str]:
    """Search-friendly spellings of what the operator typed.

    Typing "the brookhaven rp" or "Blox Fruits!!" should still resolve: try
    the raw text, a normalized form, and common filler words stripped.
    """
    raw = (text or "").strip()
    base = _norm(raw)
    out: list[str] = []

    def add(value: str) -> None:
        if value and value not in out:
            out.append(value)

    add(raw)
    add(base)
    if base.startswith("the "):
        add(base[4:])
    if base.endswith(" rp"):
        add(base[:-3])
    if base.startswith("the ") and base.endswith(" rp"):
        add(base[4:-3])
    return out


def parse_place_id(text: str) -> int | None:
    text = text.strip()
    if text.isdigit():
        return int(text)
    for pattern in (
        r"roblox\.com/games/(\d+)",
        r"[?&]placeId=(\d+)",
        r"roblox\.com/(?:experiences|games)/start\?.*?placeId=(\d+)",
        r"/(\d{6,})",
    ):
        m = re.search(pattern, text)
        if m:
            return int(m.group(1))
    return None


_HTTP_FALLBACK_UNTIL = 0.0
_HTTP_FALLBACK_SECONDS = 900.0
_HTTP_PROBE_TIMEOUT = 6


def _get_json_urllib(url: str, timeout: int, params: Any = None) -> Any:
    """Blocking stdlib fallback for hosts where aiohttp never completes.

    aiohttp reaches Roblox's TCP endpoints here but no response ever arrives,
    while curl/urllib answer immediately, so this path is the reliable one.
    """
    if params:
        try:
            query = urlencode(params, doseq=True)
        except (TypeError, ValueError):
            query = ""
        if query:
            url = url + ("&" if "?" in url else "?") + query
    request = urllib.request.Request(
        url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=max(1, int(timeout))) as resp:
            if getattr(resp, "status", 0) != 200:
                return None
            body = resp.read()
    except (OSError, ValueError):
        return None
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return None


async def _get_json(
    session: aiohttp.ClientSession, url: str, timeout: int = 25, **kwargs: Any
) -> Any:
    global _HTTP_FALLBACK_UNTIL
    if time.monotonic() >= _HTTP_FALLBACK_UNTIL:
        try:
            async with session.get(
                url,
                headers={"User-Agent": UA},
                timeout=aiohttp.ClientTimeout(total=min(timeout, _HTTP_PROBE_TIMEOUT)),
                **kwargs,
            ) as resp:
                if resp.status != 200:
                    return None
                try:
                    return await resp.json(content_type=None)
                except Exception:
                    return None
        except (asyncio.TimeoutError, aiohttp.ClientError, OSError):
            # Do not pay the same stall on every later lookup.
            _HTTP_FALLBACK_UNTIL = time.monotonic() + _HTTP_FALLBACK_SECONDS
    return await asyncio.to_thread(_get_json_urllib, url, timeout, kwargs.get("params"))


def _walk_places(node: Any, out: list[dict[str, Any]], depth: int = 0) -> None:
    if depth > 8:
        return
    if isinstance(node, dict):
        if "placeId" in node and isinstance(node.get("placeId"), int):
            out.append(node)
        for value in node.values():
            _walk_places(value, out, depth + 1)
    elif isinstance(node, list):
        for value in node:
            _walk_places(value, out, depth + 1)


def _rank_game(game: dict[str, Any], query: str) -> tuple[int, int]:
    """Favor the requested title before popularity in ambiguous searches."""
    clean = lambda value: re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()
    title = clean(game.get("name") or game.get("displayName") or "")
    wanted = clean(query)
    match = 3 if title == wanted else 2 if title.startswith(wanted) else 1 if wanted in title else 0
    try:
        playing = int(game.get("playerCount") or game.get("playing") or 0)
    except (TypeError, ValueError):
        playing = 0
    return match, playing


async def search_place(session: aiohttp.ClientSession, query: str) -> GameRef | None:
    q = query.strip()
    if not q:
        return None
    scored: list[dict[str, Any]] = []
    # apis.roblox.com rate-limits datacenter IPs hard; roproxy mirrors the
    # same omni-search endpoint, so fall back to it when the direct call
    # is throttled or unreachable.
    for host in ("https://apis.roblox.com", "https://apis.roproxy.com"):
        url = (
            f"{host}/search-api/omni-search"
            f"?searchQuery={quote(q, safe='')}"
            "&sessionId=scriptbot&pageType=all"
        )
        data = await _get_json(session, url)
        if data:
            found: list[dict[str, Any]] = []
            _walk_places(data, found)
            scored = [
                f for f in found
                if isinstance(f.get("placeId"), int) and f.get("placeId", 0) > 0
            ]
            if scored:
                break
    scored.sort(key=lambda f: _rank_game(f, q), reverse=True)
    if scored:
        best = scored[0]
        universe = best.get("universeId")
        return GameRef(
            place_id=int(best["placeId"]),
            universe_id=int(universe) if isinstance(universe, int) else None,
            name=str(best.get("name") or best.get("displayName") or ""),
            creator=_creator_name(best),
            playing=best.get("playerCount") or best.get("playing"),
        )
    # NOTE: the old games.roblox.com/v1/games/list keyword endpoint is gone
    # (404). Do not re-add an HTTP fallback here; extend GAMES_INDEX instead.
    return None


def _creator_name(node: dict[str, Any]) -> str:
    creator = node.get("creator")
    if isinstance(creator, dict):
        return str(creator.get("name") or "")
    return str(node.get("creatorName") or "")


async def resolve(session: aiohttp.ClientSession, text: str) -> GameRef:
    key = text.strip().lower()
    # Evict expired entries so the cache cannot grow without bound.
    now = time.monotonic()
    for stale in [k for k, (ts, _) in _resolve_cache.items()
                  if now - ts >= _RESOLVE_TTL]:
        _resolve_cache.pop(stale, None)
    hit = _resolve_cache.get(key)
    if hit is not None and now - hit[0] < _RESOLVE_TTL:
        cached = hit[1]
        return GameRef(
            place_id=cached.place_id,
            universe_id=cached.universe_id,
            name=cached.name,
            creator=cached.creator,
            playing=cached.playing,
            description=cached.description,
        )
    place_id = parse_place_id(text)
    if place_id is None:
        for variant in _query_variants(text):
            indexed = GAMES_INDEX.get(_norm(variant))
            if indexed is not None:
                pid, uid, name = indexed
                result = GameRef(place_id=pid, universe_id=uid, name=name)
                _resolve_cache[key] = (time.monotonic(), result)
                return result
        ref = None
        for variant in _query_variants(text):
            ref = await search_place(session, variant)
            if ref is not None:
                break
        if ref is None:
            raise RobloxError(
                f"could not resolve '{text}' to a Roblox place. Try the exact "
                "game title, a roblox.com/games link, or the place ID"
            )
        result = await enrich(session, ref)
    else:
        result = await enrich(session, GameRef(place_id=place_id))
    _resolve_cache[key] = (time.monotonic(), result)
    return result


async def enrich(session: aiohttp.ClientSession, ref: GameRef) -> GameRef:
    if ref.universe_id is None:
        for host in ("https://apis.roblox.com", "https://apis.roproxy.com"):
            data = await _get_json(
                session, f"{host}/universes/v1/places/{ref.place_id}/universe"
            )
            if isinstance(data, dict) and isinstance(data.get("universeId"), int):
                ref.universe_id = data["universeId"]
                break
    if ref.universe_id:
        data = await _get_json(
            session,
            f"https://games.roblox.com/v1/games?universeIds={ref.universe_id}",
        )
        rows = (data or {}).get("data") if isinstance(data, dict) else None
        if rows:
            row = rows[0]
            ref.name = ref.name or str(row.get("name") or "")
            creator = row.get("creator")
            creator_name = creator.get("name") if isinstance(creator, dict) else None
            ref.creator = ref.creator or str(creator_name or "")
            ref.playing = ref.playing or row.get("playing")
            if not ref.description and isinstance(row.get("description"), str):
                ref.description = row["description"][:1800]
    return ref

