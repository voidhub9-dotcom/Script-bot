"""Offline tests for OpenRouter 429 fallback and saved failed candidate artifacts."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from config import Config
from llm import ChainedLLM, LLMClient, ProviderRateLimited, _retry_after_seconds
from pipeline import Pipeline, _lua_error_context
from roblox import GameRef


class RateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_rate_limit_switches_model_and_skips_cooldown(self):
        first = LLMClient('secret', 'qwen/qwen3-coder-next',
                          'https://openrouter.ai/api/v1/chat/completions', name='openrouter')
        second = LLMClient('secret', 'nvidia/nemotron-3-ultra-550b-a55b:free',
                           'https://openrouter.ai/api/v1/chat/completions', name='openrouter:backup')
        first._complete = AsyncMock(side_effect=ProviderRateLimited('429 rate limited', 120))
        second._complete = AsyncMock(return_value='```lua\nprint(1)\n```')
        chain = ChainedLLM([first, second])
        result = await chain.chat([{'role': 'user', 'content': 'hello'}], model='qwen/qwen3-coder-next')
        self.assertIn('print(1)', result)
        self.assertEqual(second._complete.await_args.args[2], 'nvidia/nemotron-3-ultra-550b-a55b:free')
        self.assertGreater(chain.cooldowns[0], 0)
        await chain.chat([{'role': 'user', 'content': 'hello'}])
        self.assertEqual(first._complete.await_count, 1)
        self.assertEqual(second._complete.await_count, 2)

    async def test_no_fallback_surfaces_rate_limit(self):
        a = LLMClient('secret', 'qwen/a', 'https://openrouter.ai/api/v1/chat/completions', name='openrouter')
        a._complete = AsyncMock(side_effect=ProviderRateLimited('429', 25))
        chain = ChainedLLM([a])
        with self.assertRaises(ProviderRateLimited):
            await chain.chat([{'role':'user','content':'hello'}])

    async def test_fallback_configuration(self):
        config = Config(openrouter_key='secret', openrouter_model='qwen/qwen3-coder-next',
                        openrouter_fallback_models=['nvidia/nemotron-3-ultra-550b-a55b:free'])
        pipe = Pipeline(config)
        self.assertIsInstance(pipe.llm, ChainedLLM)
        self.assertEqual(len(pipe.llm.clients), 2)


class DiagnosticTests(unittest.TestCase):
    def test_exact_source_excerpt(self):
        script = '\n'.join('line ' + str(i) for i in range(1, 470))
        # Candidate errors arrive from the SB_CANDIDATE chunk set by the
        # execution wrapper; their line numbers map onto the generated file.
        result = _lua_error_context(script, ['console: sVbqH-SB_CANDIDATE_a2:451: attempt to call a nil value'])
        self.assertIn('451: line 451', result)
        self.assertNotIn('100: line 100', result)

    def test_foreign_chunk_error_not_mapped_to_candidate_lines(self):
        script = '\n'.join('line ' + str(i) for i in range(1, 470))
        result = _lua_error_context(script, ['console: randomtoken:451: attempt to call a nil value'])
        self.assertNotIn('451: line 451', result)
        self.assertIn('Snowy UI library or the bridge', result)

    def test_failed_candidate_saved_separately(self):
        with tempfile.TemporaryDirectory() as root:
            pipe = Pipeline(Config(data_dir=root), llm=object())
            ref = GameRef(place_id=123, name='Example')
            script = '\n'.join('line ' + str(i) for i in range(1, 470))
            saved = pipe._save_failed_candidate(ref, 1, script,
                        ['console: sVbqH-SB_CANDIDATE_a1:451: attempt to call a nil value'])
            source = Path(saved)
            self.assertEqual(source.read_text(), script)
            diag = source.with_suffix('.diagnostics.txt')
            self.assertIn('451: line 451', diag.read_text())
            second = pipe._save_failed_candidate(ref, 1, script, ['other'])
            self.assertNotEqual(saved, second)

    def test_retry_after_parser(self):
        self.assertEqual(_retry_after_seconds('3'), 3)
        self.assertEqual(_retry_after_seconds('not-a-date'), 60)


if __name__ == '__main__':
    unittest.main()
