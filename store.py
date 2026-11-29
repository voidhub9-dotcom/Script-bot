from __future__ import annotations

import datetime
import hashlib
import json
import logging
import os
import re
import tempfile
import uuid
from typing import Any

LOG = logging.getLogger("scriptbot.store")


def _atomic_write(path: str, data: str) -> None:
    """Commit a fully written file without exposing partial Lua/JSON."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    pending: str | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                                         prefix=".scriptbot-", suffix=".tmp",
                                         delete=False) as handle:
            pending = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(pending, path)
    finally:
        if pending and os.path.exists(pending):
            os.unlink(pending)


def utcnow() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def slugify(name: str, place_id: int = 0) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:90].strip("-")
    if not slug:
        slug = f"game-{place_id}" if place_id else "game"
    return slug


def channel_slug(name: str, place_id: int) -> str:
    suffix = f"-{place_id}"
    return slugify(name, place_id)[:100 - len(suffix)].rstrip("-") + suffix


def new_session(
    guild_id: int,
    channel_id: int,
    game: str,
    place_id: int,
    universe_id: int | None = None,
    model_filter: str = "",
) -> dict[str, Any]:
    now = utcnow()
    return {
        "guild_id": guild_id,
        "channel_id": channel_id,
        "channel_name": "",
        "game": game,
        "place_id": place_id,
        "universe_id": universe_id,
        "model_filter": model_filter,
        "model_actual": "",
        "provider": "",
        "created_at": now,
        "updated_at": now,
        "menu_message_id": None,
        "current_version": 0,
        "turns": [],
    }


class Store:
    def __init__(self, root: str) -> None:
        self.root = root
        self.sessions_dir = os.path.join(root, "sessions")
        self.exports_dir = os.path.join(root, "scripts")
        os.makedirs(self.sessions_dir, exist_ok=True)
        os.makedirs(self.exports_dir, exist_ok=True)

    def export_script(self, game: str, place_id: int, version: int, script: str) -> str:
        """Write the deliverable .lua next to the bot data and return its path."""
        slug = slugify(game, place_id) or f"place_{place_id}"
        sha = hashlib.sha256(script.encode('utf-8')).hexdigest()
        path = os.path.join(self.exports_dir, f"{slug}_{place_id}_v{version}_{sha[:12]}.lua")
        _atomic_write(path, script)
        return path

    def select_game(self, session: dict[str, Any]) -> dict[str, Any]:
        """Publish the operator's explicit game choice for the phone app.

        Session modification times are not a reliable measure of selection:
        background autobuilds and revisions can update unrelated sessions.
        """
        place_id = int(session.get("place_id") or 0)
        if place_id <= 0:
            raise ValueError("selected game has no valid place ID")
        previous = self.load_selected() or {}
        # Selecting the already-active place is idempotent. In particular,
        # clicking Fix/Re-verify must NOT kick an otherwise healthy Roblox
        # client back out of its game. A -> B -> A gets a new request ID.
        previous_id = str(previous.get("requestId") or "")
        request_id = (previous_id if int(previous.get("placeId") or 0) == place_id
                      and previous_id else uuid.uuid4().hex)
        payload = {
            "requestId": request_id,
            "placeId": place_id,
            "universeId": session.get("universe_id"),
            "game": str(session.get("game") or ""),
            "channelId": str(session.get("channel_id") or ""),
            "updatedAt": utcnow(),
        }
        path = os.path.join(self.root, "selected-game.json")
        _atomic_write(path, json.dumps(payload, ensure_ascii=False))
        return payload

    def record_game_presence(self, selected: dict[str, Any], places: set[int],
                             *, universe_match: bool = False) -> None:
        """Heartbeat used by the public panel to avoid repeated deep-links.

        Only the bridge's real, observed executor place can confirm joining.
        Never infer success from the Android Intent having been sent.
        """
        target = int(selected.get("placeId") or 0)
        if target <= 0:
            return
        payload = {
            "requestId": str(selected.get("requestId") or ""),
            "placeId": target,
            "connected": target in places or bool(universe_match),
            "universeMatch": bool(universe_match),
            "observedPlaceIds": sorted(places),
            "observedAt": utcnow(),
        }
        _atomic_write(os.path.join(self.root, "game-presence.json"),
                      json.dumps(payload, ensure_ascii=False))

    def load_selected(self) -> dict[str, Any] | None:
        """The operator's current game choice, if one has been made."""
        path = os.path.join(self.root, "selected-game.json")
        if not os.path.isfile(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        try:
            if int(data.get("placeId") or 0) <= 0:
                return None
        except (TypeError, ValueError):
            return None
        return data

    def same_place_family(self, a: int, b: int) -> bool:
        """True when both places share a universe proven from a live client."""
        return same_place_family(self.root, a, b)

    def load_game_presence(self) -> dict[str, Any] | None:
        """Return the last observed executor heartbeat for operator status only."""
        path = os.path.join(self.root, "game-presence.json")
        try:
            with open(path, encoding="utf-8") as handle:
                value = json.load(handle)
        except (OSError, ValueError):
            return None
        return value if isinstance(value, dict) else None

    def _session_path(self, channel_id: int) -> str:
        return os.path.join(self.sessions_dir, f"{channel_id}.json")

    def _script_path(self, channel_id: int, version: int) -> str:
        folder = os.path.join(self.sessions_dir, str(channel_id))
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, f"v{version}.lua")

    def save_session(self, session: dict[str, Any]) -> None:
        session["updated_at"] = utcnow()
        path = self._session_path(int(session["channel_id"]))
        _atomic_write(path, json.dumps(session, ensure_ascii=False, indent=2))

    def load_session(self, channel_id: int) -> dict[str, Any] | None:
        path = self._session_path(channel_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except ValueError:
            # Keep the corrupt file for inspection instead of letting the next
            # save silently overwrite the channel's whole turn history.
            try:
                os.replace(path, path + ".corrupt")
                LOG.warning("corrupt session file for channel %s moved to %s",
                            channel_id, path + ".corrupt")
            except OSError:
                pass
            return None
        except OSError:
            return None
        return data if isinstance(data, dict) else None

    def list_sessions(self) -> list[dict[str, Any]]:
        """All saved game-channel sessions (best effort)."""
        found: list[dict[str, Any]] = []
        try:
            names = os.listdir(self.sessions_dir)
        except OSError:
            return found
        for name in sorted(names):
            if not name.endswith(".json"):
                continue
            try:
                channel_id = int(name[: -len(".json")])
            except ValueError:
                continue
            session = self.load_session(channel_id)
            if session:
                found.append(session)
        return found

    def save_script(self, channel_id: int, version: int, script: str) -> str:
        path = self._script_path(channel_id, version)
        _atomic_write(path, script)
        return path

    def get_script(self, channel_id: int, version: int | None = None) -> str | None:
        session = self.load_session(channel_id)
        if not session:
            return None
        if version is None:
            version = int(session.get("current_version", 0))
        if version <= 0:
            return None
        path = self._script_path(channel_id, version)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        turn = next((t for t in session.get('turns', []) if t.get('n') == version), {})
        expected = turn.get('script_sha256')
        if expected is not None and hashlib.sha256(source.encode('utf-8')).hexdigest() != expected:
            LOG.error("script hash mismatch for channel %s version %s", channel_id, version)
            return None
        return source

    def append_turn(
        self,
        channel_id: int,
        kind: str,
        request: str,
        script: str,
        verified: bool,
        attempts: int,
        provider: str,
        model_actual: str,
        verification: list[str],
    ) -> dict[str, Any]:
        session = self.load_session(channel_id)
        if not session:
            raise KeyError(f"no session for channel {channel_id}")
        version = int(session.get("current_version", 0)) + 1
        session["current_version"] = version
        session["provider"] = provider
        if model_actual:
            session["model_actual"] = model_actual
        session.setdefault("turns", []).append(
            {
                "n": version,
                "ts": utcnow(),
                "kind": kind,
                "request": request[:2000],
                "verified": verified,
                "verification_level": "ui-startup" if verified else "unverified",
                "gameplay_behavior_verified": False,
                "script_sha256": hashlib.sha256(script.encode('utf-8')).hexdigest(),
                "provider": provider,
                "model_actual": model_actual,
                "attempts": attempts,
                "verification": list(verification or [])[:40],
            }
        )
        self.save_script(channel_id, version, script)
        self.save_session(session)
        return session

    def log_history(self, entry: dict[str, Any]) -> None:
        entry = dict(entry)
        entry.setdefault("ts", utcnow())
        path = os.path.join(self.root, "history.jsonl")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


PLACE_UNIVERSE_FILE = "place-universe.json"
_PLACE_UNIVERSE_LIMIT = 500


def load_place_universe(data_dir: str) -> dict[str, int]:
    """Place -> universe relations proven from a connected client."""
    path = os.path.join(data_dir, PLACE_UNIVERSE_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    clean: dict[str, int] = {}
    for key, value in raw.items():
        try:
            place, universe = int(key), int(value)
        except (TypeError, ValueError):
            continue
        if place > 0 and universe > 0:
            clean[str(place)] = universe
    return clean


def record_place_universe(data_dir: str, mapping: dict[int, int]) -> None:
    """Persist verified place -> universe pairs. Never guesses membership."""
    clean: dict[str, int] = {}
    for place, universe in (mapping or {}).items():
        try:
            place, universe = int(place), int(universe)
        except (TypeError, ValueError):
            continue
        if place > 0 and universe > 0:
            clean[str(place)] = universe
    if not clean:
        return
    current = load_place_universe(data_dir)
    current.update(clean)
    if len(current) > _PLACE_UNIVERSE_LIMIT:
        current = dict(list(current.items())[-_PLACE_UNIVERSE_LIMIT:])
    try:
        _atomic_write(os.path.join(data_dir, PLACE_UNIVERSE_FILE),
                      json.dumps(current, ensure_ascii=False, sort_keys=True))
    except OSError:
        LOG.warning("place universe cache not written")


def same_place_family(data_dir: str, a: int, b: int) -> bool:
    """True only when both places are known to share one verified universe."""
    try:
        first, second = int(a), int(b)
    except (TypeError, ValueError):
        return False
    if first <= 0 or second <= 0:
        return False
    if first == second:
        return True
    known = load_place_universe(data_dir)
    one, two = known.get(str(first)), known.get(str(second))
    return one is not None and one == two
