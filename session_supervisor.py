"""Persistent, fail-closed session state for ScriptBot's external Roblox client.

The supervisor may retry *read-only connectivity/identity probes*. It never
replays an execute/teleport/tool action after an uncertain response. A reboot
turns an in-flight verification into ``interrupted``, not success.

Presence from client labels is weak evidence; only the pipeline's live game +
JobId fingerprint is strong enough to bind one startup verification run.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Awaitable, Callable
from uuid import uuid4

SCHEMA = 1
STATES = {'unknown', 'healthy', 'degraded', 'recovering', 'quarantined', 'interrupted'}
JOB_RE = re.compile(r'^[A-Za-z0-9_-]{5,128}$')


class SessionUnavailable(RuntimeError):
    """A session is not trustworthy enough to safely continue execution."""


def _stamp() -> float:
    return time.time()


def _new(target: int = 0, universe: int = 0) -> dict:
    return dict(schema=SCHEMA, target_place_id=target, target_universe_id=universe,
                status='unknown', heartbeat_misses=0, last_presence_at=0.0,
                last_verified_at=0.0, last_error='', recovery_failures=0,
                retry_after=0.0, active_operation=None, last_operation=None,
                last_session_fingerprint=None)


def parse_fingerprint(text: str) -> dict | None:
    """Only parse an explicit marker, never bridge metadata or client labels."""
    m = re.search(r'SB_SESSION_ID:([0-9]{1,20}):([0-9]{1,20}):([A-Za-z0-9_-]{5,128})(?![A-Za-z0-9_-])', text)
    if not m:
        return None
    place, universe = int(m.group(1)), int(m.group(2))
    job = m.group(3)
    if place <= 0 or universe <= 0 or not JOB_RE.fullmatch(job):
        return None
    return {'place_id':place, 'universe_id':universe, 'job_id':job}


def same_session(before: dict | None, after: dict | None) -> bool:
    return (isinstance(before, dict) and isinstance(after, dict)
            and all(before.get(k) == after.get(k) for k in ('place_id', 'universe_id', 'job_id'))
            and bool(before.get('job_id')))


class SessionSupervisor:
    """One selected-game session, with crash-safe operation and retry checkpoints."""
    def __init__(self, data_dir: str | Path, *, threshold: int = 3,
                 cooldown_seconds: float = 60.0, now: Callable[[], float] = _stamp):
        self.path = Path(data_dir) / 'session_supervisor.json'
        self.threshold = max(1, min(int(threshold), 8))
        self.cooldown = max(1.0, float(cooldown_seconds))
        self._now = now
        self._lock = threading.RLock()
        self._recovery_lock = asyncio.Lock()
        self._corrupt = False
        self._state = self._load()
        if self._state.get('active_operation'):
            self._state['status'] = 'interrupted'
            self._state['last_error'] = 'process restarted with verification in progress; outcome unknown'
            self._state['last_operation'] = {'id': self._state['active_operation']['id'],
                                             'outcome': 'interrupted'}
            self._state['active_operation'] = None
            self._save()

    def _load(self) -> dict:
        if not self.path.exists():
            return _new()
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict) or data.get('schema') != SCHEMA or data.get('status') not in STATES:
                raise ValueError('invalid state schema')
            if not isinstance(data.get('target_place_id'), int) or not isinstance(data.get('target_universe_id'), int):
                raise ValueError('invalid target')
            if data.get('active_operation') is not None:
                op = data['active_operation']
                if not isinstance(op, dict) or not isinstance(op.get('id'), str):
                    raise ValueError('invalid operation')
            clean = _new(data['target_place_id'], data['target_universe_id'])
            clean.update({key: value for key, value in data.items() if key in clean})
            return clean
        except (ValueError, OSError, TypeError):
            self._corrupt = True
            state = _new()
            state.update(status='quarantined', last_error='invalid saved supervisor state; manual reset needed')
            return state

    def _save(self) -> None:
        """Durable replace; never put secrets, scripts, or raw bridge text here."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix='.session-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(self._state, f, ensure_ascii=True, separators=(',', ':'))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            # Durability of rename on power loss, where supported.
            if hasattr(os, 'O_DIRECTORY'):
                dirfd = os.open(self.path.parent, os.O_DIRECTORY)
                try: os.fsync(dirfd)
                finally: os.close(dirfd)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    def snapshot(self) -> dict:
        with self._lock:
            return json.loads(json.dumps(self._state))

    def _target(self, place: int, universe: int) -> None:
        if place <= 0 or universe < 0:
            raise ValueError('invalid selected target')
        previous_place = self._state['target_place_id']
        previous_universe = self._state['target_universe_id']
        if previous_place == place:
            # An absent universe ID is not a NEW game. Do not discard an
            # interrupted/quarantined operation because a heartbeat omits it.
            if universe == 0 or universe == previous_universe:
                return
            if previous_universe == 0:
                self._state['target_universe_id'] = universe
                self._save()
                return
            raise SessionUnavailable('conflicting universe for the same place; manual investigation required')
        if self._state['active_operation']:
            raise SessionUnavailable('selected game changed with verification in progress')
        if previous_place and self._state['status'] in ('interrupted','quarantined'):
            raise SessionUnavailable('previous selected game has unresolved outcome; manual reset required')
        self._state = _new(place, universe)
        self._save()

    def report_connectivity_failure(self, place: int, universe: int) -> None:
        with self._lock:
            self._target(int(place), int(universe))
            if self._state['status'] not in ('quarantined','interrupted'):
                self._state['status'] = 'degraded'
            self._state['last_error'] = 'bridge preflight or identity check failed'
            self._save()

    def observe_presence(self, place: int, universe: int, *, present: bool | None) -> dict:
        """A bridge client label is NOT verified game identity.

        ``None`` means health couldn't be queried, not a confirmed disconnect.
        """
        with self._lock:
            self._target(int(place), int(universe))
            if present is True:
                self._state['last_presence_at'] = self._now()
                self._state['heartbeat_misses'] = 0
                # We do not promote from degraded to healthy based on labels.
            elif present is False:
                self._state['heartbeat_misses'] += 1
                if self._state['heartbeat_misses'] >= self.threshold and self._state['status'] not in ('quarantined','interrupted','recovering'):
                    self._state['status'] = 'degraded'
                    self._state['last_error'] = 'client missing from repeated presence observations'
            self._save()
            return self.snapshot()

    def begin(self, place: int, universe: int, fingerprint: dict, sha: str) -> str:
        """Create durable checkpoint immediately before a potentially side-effecting execute."""
        if not re.fullmatch(r'[0-9a-f]{64}', sha):
            raise ValueError('exact Lua SHA-256 required')
        if not isinstance(fingerprint, dict) or int(fingerprint.get('place_id', 0)) <= 0 or not fingerprint.get('job_id'):
            raise SessionUnavailable('missing trustworthy live JobId')
        if int(fingerprint.get('place_id', 0)) != int(place):
            raise SessionUnavailable('live place changed before execute')
        if int(universe) > 0 and int(fingerprint.get('universe_id', 0)) != int(universe):
            raise SessionUnavailable('universe changed before execute')
        with self._lock:
            self._target(int(place), int(universe))
            known_universe = self._state['target_universe_id']
            if known_universe > 0 and int(fingerprint.get('universe_id', 0)) != known_universe:
                raise SessionUnavailable('fingerprint differs from selected game universe')
            if self._corrupt or self._state['status'] in ('quarantined', 'interrupted', 'recovering'):
                raise SessionUnavailable('session quarantined, interrupted or recovering; execution blocked')
            if self._state['active_operation']:
                raise SessionUnavailable('another operation has uncertain outcome')
            operation_id = uuid4().hex
            self._state['active_operation'] = dict(id=operation_id, started_at=self._now(),
                                                   sha256=sha, fingerprint=dict(fingerprint))
            self._state['last_error'] = ''
            self._save()
            return operation_id

    def finish(self, op_id: str, *, startup_passed: bool, after: dict | None,
               reason: str = '') -> dict:
        with self._lock:
            op = self._state.get('active_operation')
            if not isinstance(op, dict) or op.get('id') != op_id:
                raise SessionUnavailable('stale operation result; refusing to mark verified')
            continuity = same_session(op['fingerprint'], after)
            outcome = ('startup_verified' if startup_passed and continuity else
                       'session_changed' if not continuity else 'startup_failed')
            self._state['active_operation'] = None
            self._state['last_operation'] = dict(id=op_id, outcome=outcome,
                                                 sha256=op['sha256'], finished_at=self._now())
            if outcome == 'startup_verified':
                self._state.update(status='healthy', recovery_failures=0, retry_after=0.0,
                                   last_verified_at=self._now(), last_error='',
                                   last_session_fingerprint=dict(after), heartbeat_misses=0)
            else:
                self._state['status'] = 'interrupted' if outcome == 'session_changed' else 'degraded'
                self._state['last_error'] = (reason[:180] if reason else outcome)
            self._save()
            return dict(self._state['last_operation'])

    def interrupt(self, op_id: str, reason: str = 'unconfirmed execution outcome') -> None:
        """Used for cancellation/transport loss: never silently retry the action."""
        with self._lock:
            op = self._state.get('active_operation')
            if not isinstance(op, dict) or op.get('id') != op_id:
                return
            self._state['active_operation'] = None
            self._state['last_operation'] = dict(id=op_id, outcome='interrupted',
                                                 sha256=op['sha256'], finished_at=self._now())
            self._state['status'] = 'interrupted'
            self._state['last_error'] = reason[:180]
            self._save()

    async def restore_connectivity(self, place: int, universe: int,
                                   probe: Callable[[], Awaitable[bool]], *,
                                   max_attempts: int = 2, delay: float = 0.25) -> bool:
        """Bounded read-only probe retries; NO execution or gameplay replay.

        Only the caller knows how to inspect live identity, and MUST supply a
        probe that makes no gameplay changes. Backoff persists after failure.
        """
        with self._lock:
            self._target(place, universe)
            if self._corrupt or self._state['status'] in ('quarantined', 'interrupted'):
                raise SessionUnavailable('supervisor quarantined or interrupted; operator review required')
            if self._state['active_operation']:
                raise SessionUnavailable('verification in flight; cannot start recovery')
            if self._now() < self._state['retry_after']:
                raise SessionUnavailable('recovery cooldown active')
        async with self._recovery_lock:
            with self._lock:
                # Recheck AFTER acquiring lock to prevent duplicate recovery.
                if self._state['active_operation'] or self._now() < self._state['retry_after']:
                    raise SessionUnavailable('recovery already running or in cooldown')
                self._state['status'] = 'recovering'
                self._save()
            try:
                attempts = max(1, min(int(max_attempts), 3))
                for attempt in range(attempts):
                    try:
                        ready = await probe()
                    except Exception:
                        # Unknown probe exception is NOT permission to mark healthy.
                        ready = False
                    if ready is True:
                        with self._lock:
                            # A read-only probe is not a completed startup verification.
                            self._state['status'] = 'degraded'
                            self._state['last_error'] = 'bridge restored; new script verification required'
                            self._state['recovery_failures'] = 0
                            self._state['retry_after'] = 0.0
                            self._save()
                        return True
                    if attempt < attempts - 1:
                        # Cancellation can occur HERE as well as during probe().
                        await asyncio.sleep(max(0.0, min(delay * (2**attempt), 2.0)))
                with self._lock:
                    self._state['recovery_failures'] += 1
                    failures = self._state['recovery_failures']
                    self._state['status'] = 'quarantined' if failures >= self.threshold else 'degraded'
                    self._state['retry_after'] = self._now() + min(self.cooldown * (2 ** (failures-1)), 3600.0)
                    self._state['last_error'] = 'read-only bridge revalidation failed; no scripts replayed'
                    self._save()
                return False
            except BaseException:
                # Never strand the persisted state in 'recovering'. This also
                # handles shutdown/cancellation during exponential backoff.
                with self._lock:
                    if self._state['status'] == 'recovering':
                        self._state['status'] = 'interrupted'
                        self._state['last_error'] = 'recovery interrupted; operator review required'
                        self._save()
                raise

    def clear_quarantine(self, *, operator_approved: bool = False) -> None:
        if not operator_approved:
            raise SessionUnavailable('explicit operator approval required')
        with self._lock:
            if self._state['active_operation']:
                raise SessionUnavailable('verification still in progress')
            self._corrupt = False
            self._state['status'] = 'unknown'
            self._state['retry_after'] = 0.0
            self._state['recovery_failures'] = 0
            self._state['last_error'] = ''
            self._save()
