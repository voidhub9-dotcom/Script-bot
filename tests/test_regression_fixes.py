"""Regression tests for the 2026-11 fix round.

Covers three behaviours that were previously broken:
1. A *measured* startup failure (console errors, missing UI) must close the
   supervisor operation as ``startup_failed`` so a corrected script can be
   retried; only uncertain outcomes (transport loss, cancellation) may leave
   the session interrupted.
2. Malformed numeric environment values must fail with a clear ``ConfigError``
   naming the variable instead of a bare traceback.
3. The module imports used by command error handlers must resolve.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import Config, ConfigError  # noqa: E402
from session_supervisor import (  # noqa: E402
    SessionSupervisor,
    SessionUnavailable,
)


FINGERPRINT = {'place_id': 114326934417838, 'universe_id': 1, 'job_id': 'aaaaa-bbbbb-ccccc'}
SHA = 'a' * 64


class MeasuredFailureRetryTests(unittest.TestCase):
    def test_measured_startup_failure_allows_retry(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            supervisor = SessionSupervisor(tmp, now=lambda: 1_000_000.0)
            op = supervisor.begin(114326934417838, 1, FINGERPRINT, SHA)
            receipt = supervisor.finish(op, startup_passed=False, after=FINGERPRINT,
                                        reason='startup failed: new console errors after execution')
            self.assertEqual(receipt['outcome'], 'startup_failed')
            self.assertEqual(supervisor.snapshot()['status'], 'degraded')
            # The next attempt with a corrected script must be allowed.
            second = supervisor.begin(114326934417838, 1, FINGERPRINT, 'b' * 64)
            self.assertTrue(second)
            supervisor.finish(second, startup_passed=True, after=FINGERPRINT)
            self.assertEqual(supervisor.snapshot()['status'], 'healthy')

    def test_uncertain_outcome_still_blocks_retry(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            supervisor = SessionSupervisor(tmp, now=lambda: 1_000_000.0)
            op = supervisor.begin(114326934417838, 1, FINGERPRINT, SHA)
            supervisor.interrupt(op, 'cancellation cleanup unconfirmed')
            self.assertEqual(supervisor.snapshot()['status'], 'interrupted')
            with self.assertRaises(SessionUnavailable):
                supervisor.begin(114326934417838, 1, FINGERPRINT, 'b' * 64)


class ConfigEnvValidationTests(unittest.TestCase):
    def tearDown(self) -> None:
        for name in ('REQUEST_TIMEOUT', 'MAX_RUN_SECONDS', 'MONTHLY_API_BUDGET_USD',
                     'GENERATE_ATTEMPTS', 'PROFILE_OBSERVE_SECONDS'):
            os.environ.pop(name, None)

    def test_malformed_integer_names_the_variable(self) -> None:
        os.environ['REQUEST_TIMEOUT'] = 'abc'
        with self.assertRaises(ConfigError) as raised:
            Config.from_env()
        self.assertIn('REQUEST_TIMEOUT', str(raised.exception))

    def test_malformed_float_names_the_variable(self) -> None:
        os.environ['MAX_RUN_SECONDS'] = 'not-a-number'
        with self.assertRaises(ConfigError) as raised:
            Config.from_env()
        self.assertIn('MAX_RUN_SECONDS', str(raised.exception))

    def test_non_finite_budget_is_rejected(self) -> None:
        os.environ['MONTHLY_API_BUDGET_USD'] = 'inf'
        with self.assertRaises(ConfigError):
            Config.from_env()

    def test_valid_values_still_clamp(self) -> None:
        os.environ['GENERATE_ATTEMPTS'] = '99'
        cfg = Config.from_env()
        self.assertEqual(cfg.generate_attempts, 8)
        os.environ['GENERATE_ATTEMPTS'] = '0'
        self.assertEqual(Config.from_env().generate_attempts, 1)

    def test_empty_value_uses_default(self) -> None:
        os.environ['REQUEST_TIMEOUT'] = '   '
        self.assertEqual(Config.from_env().request_timeout, 420)


class CommandHandlerImportTests(unittest.TestCase):
    def test_featureplan_exactly_names_its_error_types(self) -> None:
        source = Path('discord_app.py').read_text(encoding='utf-8')
        marker = "async def featureplan"
        start = source.index(marker)
        body = source[start:start + 5000]
        clause_end = body.index('except (ValueError, OSError, MCPError')
        self.assertIn('from mcp_client import MCPError', body[:clause_end],
                      'featureplan must import MCPError before referencing it in except')


if __name__ == '__main__':
    unittest.main()
