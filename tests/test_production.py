"""Offline production gates: accounting, provider quotas, bridge health and UI evidence."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from config import Config
from llm import BudgetExceeded, ChainedLLM, LLMClient, LLMError
from pipeline import Pipeline, VerificationFailed, _new_errors
from production import ACTIVE_RUN, BridgeCircuitBreaker, RunContext, UsageLedger
from roblox import GameRef


class AccountingTests(unittest.TestCase):
    def test_monthly_usage_persists_and_unknown_is_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'usage.sqlite3'
            ledger = UsageLedger(path)
            run = RunContext('generate', place_id=123)
            ledger.record_call(run, 'openrouter', 'qwen/model',
                               {'prompt_tokens': 100, 'completion_tokens': 200, 'cost': 0.014})
            ledger.record_call(run, 'openrouter', 'fallback',
                               {'prompt_tokens': 50, 'completion_tokens': 100})
            ledger.record_run(run, 'success', 'ui', 4.0)
            # New connection after the first writer: durable and countable.
            summary = UsageLedger(path).summary()
            self.assertEqual(summary['runs'], 1)
            self.assertEqual(summary['successful_runs'], 1)
            self.assertEqual(summary['ui_verified_runs'], 1)
            self.assertEqual(summary['known_cost_usd'], 0.014)
            self.assertEqual(summary['unknown_cost_calls'], 1)
            self.assertEqual(summary['input_tokens'], 150)
            self.assertEqual(summary['output_tokens'], 300)
            self.assertEqual(len(summary['models']), 2)

    def test_no_private_prompts_or_keys_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'usage.sqlite3'
            ledger = UsageLedger(path)
            run = RunContext('generate')
            ledger.record_call(run, 'openrouter', 'qwen/model',
                               {'prompt_tokens': 1, 'completion_tokens': 2, 'cost': 0.001,
                                'prompt': 'SENSITIVE_PROMPT', 'api_key': 'SENSITIVE_KEY'})
            contents = path.read_bytes()
            self.assertNotIn(b'SENSITIVE_PROMPT', contents)
            self.assertNotIn(b'SENSITIVE_KEY', contents)

    def test_non_finite_cost_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = UsageLedger(Path(tmp) / 'usage.sqlite3')
            ledger.record_call(None, 'openrouter', 'qwen', {'cost': float('nan')})
            self.assertEqual(ledger.summary()['unknown_cost_calls'], 1)


class ModelGuardsTests(unittest.IsolatedAsyncioTestCase):
    async def test_per_run_call_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            pipe = Pipeline(Config(data_dir=tmp, max_api_requests_per_run=2), llm=object())
            token = ACTIVE_RUN.set(RunContext('generate'))
            try:
                pipe._before_model_request()
                pipe._before_model_request()
                with self.assertRaises(BudgetExceeded):
                    pipe._before_model_request()
                self.assertEqual(ACTIVE_RUN.get().provider_requests, 2)
            finally:
                ACTIVE_RUN.reset(token)

    async def test_spend_guard_rejects_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            pipe = Pipeline(Config(data_dir=tmp, monthly_api_budget_usd=0.01), llm=object())
            pipe.usage.record_call(None, 'openrouter', 'qwen', {'cost': 0.02})
            with self.assertRaisesRegex(BudgetExceeded, 'monthly API budget'):
                pipe._before_model_request()

    async def test_budget_error_does_not_fall_through_to_backup(self):
        one = AsyncMock()
        two = AsyncMock()
        one.chat = AsyncMock(side_effect=BudgetExceeded('budget reached'))
        two.chat = AsyncMock(return_value='ok')
        chain = ChainedLLM([one, two])
        with self.assertRaises(BudgetExceeded):
            await chain.chat([{'role':'user','content':'hi'}])
        two.chat.assert_not_awaited()

    async def test_usage_callback_covers_invalid_llm_reply(self):
        import aiohttp.web as web
        app = web.Application()
        async def local_handler(request):
            return web.json_response({'usage': {'prompt_tokens': 5, 'completion_tokens': 3, 'cost': 0.002},
                                      'choices': [{'message': {'content': ''}}]})
        app.router.add_post('/v1/chat/completions', local_handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                # OpenRouter URL detection only checks domain. For a local mocked
                # endpoint, deliberately redirect the URL after the branch check.
                ledger = UsageLedger(Path(tmp) / 'usage.sqlite3')
                client = LLMClient('secret', 'qwen', f'http://127.0.0.1:{port}/v1/chat/completions')
                client.usage_reporter = lambda provider, model, usage: ledger.record_call(None, provider, model, usage)
                with self.assertRaises(LLMError):
                    await client.chat([{'role': 'user', 'content': 'hi'}])
                self.assertEqual(ledger.month_cost(), 0.002)
        finally:
            await runner.cleanup()


class BridgeGuardsTests(unittest.IsolatedAsyncioTestCase):
    async def test_unhealthy_preflight_opens_breaker_without_model_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            pipe = Pipeline(Config(data_dir=tmp, bridge_breaker_threshold=2), llm=object())
            mcp = AsyncMock()
            mcp.__aenter__.return_value = mcp
            mcp.list_tools = AsyncMock(return_value=[])
            mcp.find_tool = lambda *args: None
            with patch.object(pipe, '_mcp', return_value=mcp):
                for _ in range(2):
                    with self.assertRaises(VerificationFailed):
                        await pipe._bridge_preflight(GameRef(123), [])
                self.assertFalse(pipe.bridge_breaker.allow())
                with self.assertRaises(VerificationFailed) as cm:
                    await pipe._bridge_preflight(GameRef(123), [])
                self.assertIn('bridge circuit open', ' '.join(cm.exception.log))
            self.assertEqual(mcp.__aenter__.await_count, 2)

    async def test_strict_hook_missing_cannot_pass_with_new_gui(self):
        with tempfile.TemporaryDirectory() as tmp:
            pipe = Pipeline(Config(data_dir=tmp), llm=object())
            pipe._STARTUP_SETTLE_SECONDS = 0
            pipe._SOAK_SECONDS = 0
            pipe._HOOK_GRACE_POLL_SECONDS = 0
            mcp = AsyncMock()
            mcp.__aenter__.return_value = mcp
            mcp.find_tool = lambda *args: args[0]
            mcp.arg_key = lambda *args: 'code'
            mcp.call_tool = AsyncMock(return_value='script executed')
            with patch.object(pipe, '_mcp', return_value=mcp), \
                 patch.object(pipe, '_select_client', new=AsyncMock(return_value=True)), \
                 patch.object(pipe, '_probe_place', new=AsyncMock(return_value=True)), \
                 patch.object(pipe, '_console', new=AsyncMock(side_effect=[['boot'], ['boot'], ['boot']])), \
                 patch.object(pipe, '_gui_names', new=AsyncMock(side_effect=[['other'], ['other','SnowyHub']])), \
                 patch.object(pipe, '_snowy_state', new=AsyncMock(return_value=False)), \
                 patch.object(pipe, '_session_fingerprint', new=AsyncMock(return_value={
                     'place_id':123,'universe_id':888,'job_id':'job-1234'})):
                passed, details = await pipe._verify('print(1)', GameRef(123), [])
            self.assertFalse(passed)
            self.assertIn('unload hook not callable', ' '.join(details))

    def test_stack_markers_are_not_separate_failures(self):
        trace = ['[MessageError t=1] chunk:451: attempt to call a nil value',
                 'Stack Begin', 'Players.x:451', 'Stack End']
        result = _new_errors(['boot'], trace)
        self.assertEqual(len(result), 1)
        self.assertIn('Stack Begin', result[0])
        self.assertIn('Stack End', result[0])
        self.assertEqual(_new_errors(trace, trace), [])
        self.assertEqual(len(_new_errors(trace, trace + trace)), 1)


class CircuitTests(unittest.TestCase):
    def test_recovery_resets_open_state(self):
        b = BridgeCircuitBreaker(failures_to_open=2, cooldown=120)
        b.bad()
        self.assertTrue(b.allow())
        b.bad()
        self.assertFalse(b.allow())
        b.good()
        self.assertTrue(b.allow())


if __name__ == '__main__':
    unittest.main()
