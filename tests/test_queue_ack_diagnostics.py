"""Queue bridge execution acknowledgment and state persistence checks."""
import unittest
from unittest.mock import AsyncMock
from auto_queue import parse_status, PROBE_MARKER, START_MARKER
from pipeline import Pipeline
from roblox import GameRef


class FakeBridge:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.tool_defs = {'get-data-by-code': {'inputSchema': {'properties': {'code': {'type': 'string'}}}}}
        self.calls = []
    def find_tool(self, *names):
        return next((n for n in names if n in self.tool_defs), None)
    def arg_key(self, tool, *fields):
        return 'code' if tool else None
    async def call_tool(self, tool, args):
        self.calls.append(args['code'])
        return next(self.outputs)


class QueueAckTests(unittest.IsolatedAsyncioTestCase):
    def test_serialized_return_values(self):
        self.assertEqual(parse_status('{"SB_QUEUE_START:moving",n=1}', START_MARKER), 'moving')
        self.assertEqual(parse_status('[client=22]\n{"SB_QUEUE_PROBE:written",n=1}', PROBE_MARKER), 'written')
    def test_does_not_trust_code_echo(self):
        self.assertIsNone(parse_status('executed code: return "SB_QUEUE_START:moving"', START_MARKER))
    async def test_probe_missing_return_does_not_move(self):
        pipe = object.__new__(Pipeline)
        bridge = FakeBridge([''])
        warnings = []
        result = await pipe._auto_enter_gameplay(bridge, GameRef(place_id=11, universe_id=99), warnings)
        self.assertFalse(result)
        self.assertEqual(len(bridge.calls), 1)
        self.assertIn('no Lua return value', warnings[0])
    async def test_probe_state_not_shared_does_not_move(self):
        pipe = object.__new__(Pipeline)
        bridge = FakeBridge(['{"SB_QUEUE_PROBE:written",n=1}', '{"SB_QUEUE_PROBE:not-visible",n=1}'])
        warnings = []
        result = await pipe._auto_enter_gameplay(bridge, GameRef(place_id=11, universe_id=99), warnings)
        self.assertFalse(result)
        self.assertEqual(len(bridge.calls), 2)
        self.assertIn('not-visible', warnings[0])

if __name__ == '__main__': unittest.main()
