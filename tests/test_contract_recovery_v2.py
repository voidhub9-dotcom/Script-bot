"""Provider rejection and stable continuation regression tests (no network)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config
from llm import ChainedLLM, ProviderContractError
from pipeline import Pipeline, _preflight_issues, _contract_candidate, _contract_retry_history
from roblox import GameRef


class FakeProvider:
    def __init__(self, name, replies):
        self.name = name
        self.last_provider = name
        self.last_model_actual = name
        self.replies = iter(replies)
        self.requests = []

    async def chat(self, history, **kwargs):
        self.requests.append([dict(m) for m in history])
        answer = next(self.replies)
        if isinstance(answer, Exception):
            raise answer
        return answer


class ContractRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_failed_models_preserve_best_candidate_and_reasons(self):
        a = FakeProvider('bad1', ['```lua\nprint(1)\n```'])
        b = FakeProvider('bad2', ['```lua\nprint(2)\n```'])
        pipeline = Pipeline(Config(), llm=ChainedLLM([a, b]))
        with self.assertRaises(ProviderContractError) as got:
            await pipeline._generate_chat([{'role': 'user', 'content': 'make UI'}], '', 1)
        exc = got.exception
        self.assertIn('Snowy UI', exc.detail)
        code, incomplete = _contract_candidate(exc)
        self.assertTrue(code.startswith('print('))
        self.assertFalse(incomplete)
        self.assertEqual(len(a.requests), 1)
        self.assertEqual(len(b.requests), 1)

    async def test_next_attempt_receives_failed_candidate_and_fix_details(self):
        raw = '```lua\n' + ('local broken = 1\n'*20) + '```'
        exc = ProviderContractError('bad script', raw_response=raw,
                                    detail='calls undefined Snowy method (:Set)')
        code, incomplete = _contract_candidate(exc)
        hist = _contract_retry_history(
            [{'role':'system','content':'system'}, {'role':'user','content':'original task'}],
            exc, code, incomplete,
        )
        self.assertIn('original task', hist[1]['content'])
        self.assertIn('local broken', hist[-2]['content'])
        self.assertIn('(:Set)', hist[-1]['content'])

    async def test_incomplete_candidate_never_becomes_reference_solution(self):
        exc = ProviderContractError('bad', raw_response='```lua\nlocal broken = 1',
                                    detail='reply never completed')
        code, incomplete = _contract_candidate(exc)
        hist = _contract_retry_history(
            [{'role':'system','content':'sys'},{'role':'user','content':'task'}],
            exc, code, incomplete,
        )
        self.assertTrue(incomplete)
        self.assertEqual(len(hist), 3)
        self.assertIn('incomplete', hist[-1]['content'])

    async def test_continuation_never_switches_to_other_model(self):
        first = FakeProvider('a', ['malformed'])
        second = FakeProvider('b', ['partial chunk', 'continued chunk'])
        chain = ChainedLLM([first, second])
        output = await chain.chat([], accept=lambda text: text != 'malformed')
        self.assertEqual(output, 'partial chunk')
        continuation = await chain.continue_chat([{'role':'user','content':'continue'}])
        self.assertEqual(continuation, 'continued chunk')
        self.assertEqual(len(first.requests), 1)
        self.assertEqual(len(second.requests), 2)

    async def test_continuation_error_does_not_fallback_to_unrelated_model(self):
        a = FakeProvider('a', ['original', ProviderContractError('no continuation')])
        b = FakeProvider('b', ['unrelated continuation'])
        chain = ChainedLLM([a, b])
        self.assertEqual(await chain.chat([]), 'original')
        with self.assertRaises(ProviderContractError):
            await chain.continue_chat([])
        self.assertEqual(len(b.requests), 0)

    async def test_concurrent_task_model_choice_isolated(self):
        first = FakeProvider('a', ['first', 'first continued'])
        second = FakeProvider('b', ['second'])
        chain = ChainedLLM([first, second])
        async def task_one():
            await chain.chat([])
            await self._yield_once()
            return await chain.continue_chat([])
        async def task_two():
            await chain.chat([], provider_offset=1)
        import asyncio
        a, _ = await asyncio.gather(task_one(), task_two())
        self.assertEqual(a, 'first continued')
        self.assertEqual(len(first.requests), 2)
        self.assertEqual(len(second.requests), 1)

    async def _yield_once(self):
        import asyncio
        await asyncio.sleep(0)

    async def test_contract_rejection_is_saved_and_followed_by_repair(self):
        from tests.test_hardening import GOOD
        initial = ProviderContractError(
            'model returned invalid Lua',
            raw_response='```lua\n' + GOOD + '\nlabel:Set(5)\n```',
            detail='Snowy Label has no :Set method',
        )
        fake = FakeProvider('testing', [initial, '```lua\n' + GOOD + '\n```'])
        pipe = Pipeline(Config(), fake)
        ref = GameRef(345, name='Sample')
        with patch('roblox.resolve', new=AsyncMock(return_value=ref)), patch.object(
            pipe, '_gather', new=AsyncMock(return_value=('context', ''))
        ), patch.object(pipe, '_preserve_rejected', new=AsyncMock()) as saved:
            res = await pipe.generate('Sample', feature='show a status', verify=False, max_attempts=2)
        self.assertEqual(res.attempts, 2)
        self.assertEqual(saved.await_count, 1)
        self.assertIn('no :Set', fake.requests[1][-1]['content'])

    async def test_reject_unsupported_methods_on_non_value_controls(self):
        for owner in ('Label', 'Button', 'Section', 'Window', 'Tab'):
            code = f'local item = section:{owner}("x")\nitem:Set(1)\n'
            self.assertIn(f'Snowy {owner}', '\n'.join(_preflight_issues(code)))
        good = 'local setting = section:Slider({Text="x"})\nsetting:Set(2)\n'
        self.assertEqual(_preflight_issues(good), [])


if __name__ == '__main__':
    unittest.main()
