"""Durable metering and fail-closed controls for ScriptBot.

Costs are only billed amounts reported by the provider. Unknown costs are never
assumed to be zero. The local USD ceiling is a secondary soft guard; configure
an OpenRouter per-key monthly hard limit to enforce spending upstream.
"""
from __future__ import annotations

import asyncio
import contextvars
from contextlib import contextmanager
import datetime as dt
import functools
import json
import math
import os
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4


@dataclass
class RunContext:
    kind: str
    run_id: str = field(default_factory=lambda: uuid4().hex)
    place_id: int = 0
    provider_requests: int = 0
    selection_request_id: str = ""
    accounted_cost_usd: float = 0.0
    unknown_cost_calls: int = 0
    inventory_snapshot: dict | None = None
    remote_observations: list[dict] = field(default_factory=list)
    provider_calls: list[dict] = field(default_factory=list)


ACTIVE_RUN: contextvars.ContextVar[RunContext | None] = contextvars.ContextVar(
    "scriptbot_active_run", default=None
)


class SelectionChanged(RuntimeError):
    """Work bound to an earlier operator selection must not execute or publish."""


def selected_request(data_dir: str) -> dict:
    try:
        value = json.loads((Path(data_dir) / 'selected-game.json').read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def assert_selection(data_dir: str, run: RunContext | None) -> None:
    """Abort only when a newer explicit selection superseded this run.

    Comparing place ids here would abort every run in a channel that is not the
    most recent global selection, which is normal operation (each game channel
    keeps its own selection). The request token is the supersede signal.
    """
    if run is None or not run.selection_request_id:
        return
    current = selected_request(data_dir)
    if not current.get('requestId'):
        return
    if current.get('requestId') != run.selection_request_id:
        raise SelectionChanged(
            'Game selection changed; older work was superseded before execution/delivery'
        )


def utc_month() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")


def _nonnegative_number(raw: Any) -> float | None:
    if isinstance(raw, bool):
        return None
    try:
        n = float(raw)
    except (ValueError, TypeError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


class UsageLedger:
    """SQLite is transactional across workers, including after a VPS restart."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    period TEXT NOT NULL,
                    run_id TEXT,
                    place_id INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL,
                    completion_tokens INTEGER NOT NULL,
                    cost_usd REAL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_calls_period ON calls(period);
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    period TEXT NOT NULL,
                    place_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    level TEXT NOT NULL,
                    provider_requests INTEGER NOT NULL,
                    elapsed_seconds REAL NOT NULL,
                    recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_runs_period ON runs(period);
            """)

    @contextmanager
    def _conn(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.execute("PRAGMA busy_timeout = 15000")
        try:
            with db:
                yield db
        finally:
            db.close()

    def record_call(self, run: RunContext | None, provider: str, model: str,
                    usage: dict[str, Any]) -> None:
        cost = _nonnegative_number(usage.get("cost"))
        prompt = _nonnegative_number(usage.get("prompt_tokens"))
        completion = _nonnegative_number(usage.get("completion_tokens"))
        with self._conn() as db:
            db.execute(
                """INSERT INTO calls (period,run_id,place_id,provider,model,prompt_tokens,completion_tokens,cost_usd)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (utc_month(), run.run_id if run else None,
                 run.place_id if run else 0, provider, model,
                 int(prompt or 0), int(completion or 0), cost),
            )
        if run is not None:
            run.provider_calls.append({'provider': provider, 'model': model,
                                       'cost_usd': cost, 'input_tokens': int(prompt or 0),
                                       'output_tokens': int(completion or 0)})
            if cost is None:
                run.unknown_cost_calls += 1
            else:
                run.accounted_cost_usd += cost

    def record_run(self, run: RunContext, outcome: str, level: str, elapsed: float) -> None:
        with self._conn() as db:
            db.execute(
                """INSERT OR REPLACE INTO runs
                   (run_id,period,place_id,kind,outcome,level,provider_requests,elapsed_seconds)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (run.run_id, utc_month(), run.place_id, run.kind, outcome, level,
                 run.provider_requests, round(elapsed, 2)),
            )

    def month_cost(self) -> float:
        with self._conn() as db:
            row = db.execute("SELECT COALESCE(SUM(cost_usd),0) FROM calls WHERE period=?",
                             (utc_month(),)).fetchone()
        return float(row[0] or 0)

    def summary(self, month: str | None = None) -> dict[str, Any]:
        month = month or utc_month()
        with self._conn() as db:
            calls = db.execute("""SELECT COUNT(*), COALESCE(SUM(cost_usd),0),
                SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END),
                COALESCE(SUM(prompt_tokens),0), COALESCE(SUM(completion_tokens),0)
                FROM calls WHERE period=?""", (month,)).fetchone()
            runs = db.execute("""SELECT COUNT(*),
                SUM(CASE WHEN outcome='success' THEN 1 ELSE 0 END),
                SUM(CASE WHEN level='ui' AND outcome='success' THEN 1 ELSE 0 END),
                COALESCE(SUM(provider_requests),0)
                FROM runs WHERE period=?""", (month,)).fetchone()
            models = db.execute("""SELECT model, COUNT(*), COALESCE(SUM(cost_usd),0),
                SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END)
                FROM calls WHERE period=? GROUP BY model ORDER BY SUM(cost_usd) DESC LIMIT 8""",
                (month,)).fetchall()
        return {
            "period": month, "calls_reported": int(calls[0] or 0),
            "known_cost_usd": round(float(calls[1] or 0), 6),
            "unknown_cost_calls": int(calls[2] or 0),
            "input_tokens": int(calls[3] or 0), "output_tokens": int(calls[4] or 0),
            "runs": int(runs[0] or 0), "successful_runs": int(runs[1] or 0),
            "ui_verified_runs": int(runs[2] or 0),
            "requests_started": int(runs[3] or 0),
            "models": [(str(row[0]), int(row[1]), round(float(row[2]), 6), int(row[3]))
                       for row in models],
        }


class BridgeCircuitBreaker:
    def __init__(self, failures_to_open: int = 2, cooldown: float = 120):
        self.threshold = max(1, failures_to_open)
        self.cooldown = max(1.0, cooldown)
        self.failures = 0
        self.open_until = 0.0

    def allow(self) -> bool:
        return time.monotonic() >= self.open_until

    def remaining(self) -> int:
        return max(0, int(self.open_until - time.monotonic()) + 1)

    def bad(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.open_until = time.monotonic() + self.cooldown

    def good(self) -> None:
        self.failures = 0
        self.open_until = 0.0


def tracked(kind: str):
    """Log each top-level operation once, including cancellations and errors."""
    def decorate(func):
        @functools.wraps(func)
        async def wrapper(self, *args, **kwargs):
            run = RunContext(kind=kind)
            run.selection_request_id = str(selected_request(self.config.data_dir).get('requestId') or '')
            if args and hasattr(args[0], "place_id"):
                run.place_id = int(args[0].place_id or 0)
            token = ACTIVE_RUN.set(run)
            start = time.monotonic()
            outcome = "failed"
            level = "none"
            try:
                async with asyncio.timeout(self.config.max_run_seconds):
                    result = await func(self, *args, **kwargs)
                run.place_id = int(result.game.place_id or 0)
                assert_selection(self.config.data_dir, run)
                result.selection_request_id = run.selection_request_id
                outcome = "success"
                level = "ui" if result.verified else "unverified"
                result.verification_level = level
                result.known_api_cost_usd = round(run.accounted_cost_usd, 6)
                result.unknown_api_cost_calls = run.unknown_cost_calls
                result.feature_audit['provenance'] = {
                    'run_id': run.run_id, 'provider': result.provider,
                    'model': result.model_actual, 'provider_calls': run.provider_calls,
                    'requests_started': run.provider_requests,
                    'known_cost_usd': result.known_api_cost_usd,
                    'unknown_cost_calls': run.unknown_cost_calls,
                    'cost_is_hard_limit': False,
                    'startup_checked': result.verified,
                    'gameplay_behavior_verified': False,
                }
                return result
            except BaseException as exc:
                if isinstance(exc, asyncio.CancelledError):
                    outcome = "cancelled"
                elif isinstance(exc, TimeoutError):
                    outcome = "timed_out"
                raise
            finally:
                try:
                    self.usage.record_run(run, outcome, level, time.monotonic() - start)
                finally:
                    ACTIVE_RUN.reset(token)
        return wrapper
    return decorate
