"""Regression tests for missing-code, malformed UI, stale readiness and retries."""
from __future__ import annotations

import asyncio
import tempfile
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config
from llm import LLMError, extract_lua, extract_lua_info
from llm_cli import extract_answer
from pipeline import (
    Pipeline, VerificationFailed, _runtime_retry_history, _safe_error,
    _script_issues, _stitch_lua,
)
from roblox import GameRef

GOOD = '''-- Snowy Studios example
local url = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local Library = loadstring(game:HttpGet(url))()
local window = Library:Window({ Title = "Snowy Studios", Subtitle = "Example" })
window:Tab({ Name = "UI Settings" })
getgenv().SnowyStudiosUnload = function() Library:Unload() end
print("Example loaded")
'''


class FakeLLM:
    last_provider = "fake"
    last_model_actual = "test"

    def __init__(self, replies):
        self.replies = iter(replies)
        self.histories = []

    async def chat(self, history, **kwargs):
        self.histories.append([dict(item) for item in history])
        item = next(self.replies)
        if isinstance(item, Exception):
            raise item
        return item


class ParsingTests(unittest.TestCase):
    def test_transport_around_fence(self):
        text = '@@BEGIN@@\n```lua\n' + GOOD + '```\n@@END@@'
        code, incomplete = extract_lua_info(text)
        self.assertEqual(code, GOOD.strip())
        self.assertFalse(incomplete)
        self.assertFalse(code.startswith('```'))

    def test_bare_lua_is_complete(self):
        self.assertEqual(extract_lua_info(GOOD), (GOOD.strip(), False))

    def test_incomplete_code_fence_requests_continuation(self):
        code, incomplete = extract_lua_info('Intro\n```lua\n' + GOOD)
        self.assertIn('Library:Window', code)
        self.assertTrue(incomplete)

    def test_missing_transport_end_requests_continuation(self):
        code, incomplete = extract_lua_info('@@BEGIN@@\n```lua\n' + GOOD + '```')
        self.assertIn('Library:Window', code)
        self.assertTrue(incomplete)

    def test_no_lua_from_prose(self):
        self.assertEqual(extract_lua('Planning implementation. I cannot generate code.'), '')

    def test_cli_never_falls_back_to_chrome(self):
        self.assertEqual(extract_answer('│ Enter a coding task\nMore chrome'), '')
        unfinished = extract_answer('@@BEGIN@@\n```lua\nprint(1)\nEnter a coding task')
        self.assertTrue(unfinished.startswith('@@BEGIN@@'))

    def test_continuations_remove_overlapping_lines(self):
        first = 'local x = 1\nlocal y = 2\nprint(x)'
        second = 'local y = 2\nprint(x)\nprint(y)'
        self.assertEqual(_stitch_lua(first, second), 'local x = 1\nlocal y = 2\nprint(x)\nprint(y)')
        self.assertEqual(_stitch_lua('print(1)', 'print(1)'), 'print(1)')

    def test_comment_is_not_accepted_as_snowy_ui(self):
        fake = '--[[\n' + GOOD + '\n]]\n' + ('print("x")\n' * 25)
        self.assertIn('Snowy UI library load is missing', _script_issues(fake))
        self.assertEqual(_script_issues(GOOD), [])

    def test_empty_ui_callbacks_not_accepted(self):
        bad = GOOD + '\nsection:Toggle({Text="x", Callback=function() end})\n'
        self.assertIn('empty UI callback found', _script_issues(bad))

    def test_failure_prompt_bounded(self):
        root = [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'user goal'}]
        short = _runtime_retry_history(root, GOOD, 'runtime failed')
        self.assertIn('```lua', short[-2]['content'])
        self.assertEqual(short[-1]['role'], 'user')
        big = _runtime_retry_history(root, 'x' * 50_000, 'runtime failed')
        self.assertLess(sum(len(m['content']) for m in big), 10_000)

    def test_provider_error_redacted(self):
        self.assertNotIn('abc123', _safe_error(LLMError('Bearer abc123 failed')))


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_long_running_lock_does_not_expire(self):
        pipe = Pipeline(Config(), llm=object())
        self.assertEqual(pipe._claim('gen:123'), 'gen:123')
        pipe._run_locks['gen:123'] = (time.monotonic() - 999_999, None)
        self.assertIsNone(pipe._claim('gen:123'))
        self.assertIsNone(pipe._claim('rev:123'))
        pipe._release('gen:123')
        self.assertEqual(pipe._claim('gen:123'), 'gen:123')

    async def test_stale_release_never_drops_newer_lock(self):
        pipe = Pipeline(Config(), llm=object())
        self.assertEqual(pipe._claim('gen:123'), 'gen:123')
        # Simulate the Stop button force-clearing the lock, a new run
        # claiming it, and then the OLD task's finally firing.
        pipe._run_locks.pop('gen:123')
        self.assertEqual(pipe._claim('gen:123'), 'gen:123')
        other = asyncio.create_task(asyncio.sleep(0))
        await other
        pipe._run_locks['gen:123'] = (time.monotonic(), other)
        pipe._release('gen:123')  # current task != owning task: must not pop
        self.assertIn('gen:123', pipe._run_locks)

    async def test_provider_outage_retries_and_recovers(self):
        llm = FakeLLM([LLMError('temporary outage'), '```lua\n' + GOOD + '```'])
        pipe = Pipeline(Config(), llm)
        ref = GameRef(place_id=345, name='Example')
        with patch('roblox.resolve', new=AsyncMock(return_value=ref)), patch.object(
            pipe, '_gather', new=AsyncMock(return_value=('context', ''))
        ):
            result = await pipe.generate('Example', feature='show a status', verify=False, max_attempts=2)
        self.assertEqual(result.attempts, 2)
        self.assertFalse(result.verified)
        self.assertIn('Library:Window', result.script)
        self.assertEqual(len(llm.histories), 2)
        self.assertIn('complete Luau file', llm.histories[1][-1]['content'])

    async def test_all_providers_failing_produces_useful_log(self):
        llm = FakeLLM([LLMError('unavailable'), LLMError('still unavailable')])
        pipe = Pipeline(Config(universal_toolkit=False), llm)
        ref = GameRef(place_id=345, name='Example')
        with patch('roblox.resolve', new=AsyncMock(return_value=ref)), patch.object(
            pipe, '_gather', new=AsyncMock(return_value=('context', ''))
        ):
            with self.assertRaises(VerificationFailed) as ctx:
                await pipe.generate('Example', feature='show a status', verify=False, max_attempts=2)
        self.assertEqual(len(ctx.exception.log), 2)
        self.assertIn('model provider error', ctx.exception.log[1])

    async def test_all_providers_failing_keeps_the_reasons_when_the_toolkit_is_delivered(self):
        llm = FakeLLM([LLMError('unavailable'), LLMError('still unavailable')])
        pipe = Pipeline(Config(), llm)
        ref = GameRef(place_id=345, name='Example')
        with patch('roblox.resolve', new=AsyncMock(return_value=ref)), patch.object(
            pipe, '_gather', new=AsyncMock(return_value=('context', ''))
        ):
            result = await pipe.generate('Example', feature='show a status', verify=False, max_attempts=2)
        report = result.feature_audit['request_fulfillment']
        self.assertFalse(report['requested_feature_built'])
        self.assertIn('model provider error', ' '.join(report['build_failure']))

    async def test_runtime_missing_gui_never_approved(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        pipe = Pipeline(Config(data_dir=data.name), llm=object())
        bridge = MagicMock()
        bridge.list_tools = AsyncMock(return_value=['execute-file'])
        bridge.call_tool = AsyncMock(return_value='ok')
        bridge.find_tool.side_effect = lambda *args: args[0]
        bridge.arg_key.side_effect = lambda *args: args[1]
        bridge.__aenter__.return_value = bridge
        bridge.__aexit__.return_value = None
        pipe._mcp = lambda: bridge
        with patch.object(pipe, '_select_client', new=AsyncMock(return_value=True)), patch.object(
            pipe, '_probe_place', new=AsyncMock(return_value=True)
        ), patch.object(pipe, '_snowy_state', new=AsyncMock(side_effect=[False, True])), patch.object(
            pipe, '_gui_names', new=AsyncMock(side_effect=[['Main'], ['Main']])
        ), patch.object(pipe, '_console', new=AsyncMock(side_effect=[[], ['Example loaded'], ['Example loaded']])), patch.object(
            pipe, '_session_fingerprint', new=AsyncMock(return_value={
                'place_id':345, 'universe_id':999, 'job_id':'job-3456'})):
            pipe._STARTUP_SETTLE_SECONDS = 0
            pipe._SOAK_SECONDS = 0
            passed, log = await pipe._verify(GOOD, GameRef(345, name='Example'), [])
        self.assertFalse(passed)
        self.assertIn('no new ScreenGui', '\n'.join(log))

    async def test_stale_unload_hook_blocks_verification(self):
        pipe = Pipeline(Config(), llm=object())
        bridge = MagicMock()
        bridge.list_tools = AsyncMock(return_value=['execute-file'])
        bridge.call_tool = AsyncMock(return_value='ok')
        bridge.find_tool.side_effect = lambda *args: args[0]
        bridge.arg_key.side_effect = lambda *args: args[1]
        bridge.__aenter__.return_value = bridge
        pipe._mcp = lambda: bridge
        with patch.object(pipe, '_select_client', new=AsyncMock(return_value=True)), patch.object(
            pipe, '_probe_place', new=AsyncMock(return_value=True)
        ), patch.object(pipe, '_snowy_state', new=AsyncMock(return_value=True)), patch(
            'pipeline._FORCE_CLEAN_POLL_SECONDS', 0.01
        ), patch('pipeline._REJOIN_POLL_SECONDS', 0.01), patch(
            'pipeline._REJOIN_POLLS', 2
        ):
            passed, log = await pipe._verify(GOOD, GameRef(345), [])
        self.assertFalse(passed)
        self.assertIn('clean Snowy readiness baseline', '\n'.join(log))


if __name__ == '__main__':
    unittest.main()

# pytest/unittest discovery sees this class even though it appears after __main__.
class ProviderFailoverTests(unittest.IsolatedAsyncioTestCase):
    async def test_structurally_bad_provider_falls_through(self):
        from llm import ChainedLLM
        first = FakeLLM(['I will write a plan instead of code'])
        second = FakeLLM(['```lua\n' + GOOD + '```'])
        chain = ChainedLLM([first, second])
        pipe = Pipeline(Config(), chain)
        code = await pipe._generate_chat([{'role':'user','content':'make script'}], '', 1)
        self.assertIn('Library:Window', code)
        self.assertEqual(len(first.histories), 1)
        self.assertEqual(len(second.histories), 1)

    async def test_all_structurally_bad_providers_raise(self):
        from llm import ChainedLLM
        chain = ChainedLLM([FakeLLM(['No script']), FakeLLM(['```lua\nprint(1)\n```'])])
        pipe = Pipeline(Config(), chain)
        with self.assertRaises(LLMError):
            await pipe._generate_chat([{'role':'user','content':'make script'}], '', 1)

    async def test_stop_cancels_freebuff_worker(self):
        import threading
        from llm_cli import FreebuffCLIClient
        started = threading.Event()
        stopped = threading.Event()
        client = FreebuffCLIClient(binary='/does/not/matter')

        def fake_run(messages, model, max_tokens, on_token, stop_event):
            started.set()
            assert stop_event is not None
            if stop_event.wait(3):
                stopped.set()
                raise LLMError('cancelled')
            raise AssertionError('cancel flag was never signalled')

        client._run_once = fake_run
        task = asyncio.create_task(client.chat([{'role':'user','content':'x'}]))
        await asyncio.wait_for(asyncio.to_thread(started.wait), timeout=1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(stopped.is_set())
