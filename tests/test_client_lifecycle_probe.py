"""Read-only MCP client lifecycle regression checks."""
import asyncio
import unittest
from config import Config
from production_readiness import probe_bridge

CFG = Config(mcp_url='http://127.0.0.1:16384/mcp')


def fake_factory(*, clients, inspections):
    calls = []
    state = {'index': 0}
    class Fake:
        def __init__(self, *_args, **_kw):
            self.index = state['index']
            state['index'] += 1
        async def __aenter__(self):
            return self
        async def __aexit__(self, *_args):
            return False
        async def list_tools(self):
            return ['list-clients','get-data-by-code']
        def find_tool(self, *names):
            if 'list-clients' in names:
                return 'list-clients'
            if 'get-data-by-code' in names:
                return 'get-data-by-code'
        def arg_key(self, *_args):
            return 'code'
        async def call_tool(self, name, args):
            calls.append((name, dict(args)))
            if name == 'list-clients':
                return clients[min(self.index, len(clients)-1)]
            item = inspections[min(self.index, len(inspections)-1)]
            if isinstance(item, Exception):
                raise item
            return item
    return Fake, calls, state


class ClientLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_expired_registry_never_calls_inspection(self):
        factory, calls, state = fake_factory(clients=['No Roblox clients connected'], inspections=['SB_SESSION_ID:123:456:jobid12345'])
        result = await probe_bridge(CFG, target_place=123, target_universe=456, client_factory=factory)
        self.assertEqual(result['reason'], 'no_registered_client')
        self.assertEqual(result['client_presence'], 'no_registered_client')
        self.assertFalse(result['bridge_ready'])
        self.assertEqual([call[0] for call in calls], ['list-clients'])
        self.assertEqual(state['index'], 1)

    async def test_transient_handler_error_then_reconnect(self):
        factory, calls, state = fake_factory(
            clients=['id | user @ Blox Fruits (place=123)', 'id | user @ Blox Fruits (place=123)'],
            inspections=['ERROR: client expired', 'SB_SESSION_ID:123:456:jobid12345'])
        result = await probe_bridge(CFG, target_place=123, target_universe=456, timeout=5, client_factory=factory)
        self.assertEqual(result['reason'], None)
        self.assertEqual(result['identity'], 'matched')
        self.assertEqual(result['inspection_attempts'], 2)
        self.assertEqual(state['index'], 2)
        self.assertTrue(all(call[0] in ('list-clients','get-data-by-code') for call in calls))

    async def test_wrong_game_is_not_retried(self):
        factory, calls, state = fake_factory(
            clients=['id | user @ Blox Fruits (place=789)'],
            inspections=['SB_SESSION_ID:789:999:jobid12345'])
        result = await probe_bridge(CFG, target_place=123, target_universe=456, timeout=5, client_factory=factory)
        self.assertEqual(result['reason'], 'connected_to_other_universe')
        self.assertEqual(state['index'], 1)
        self.assertFalse(result['bridge_ready'])

    async def test_repeated_handler_error_stays_not_ready(self):
        factory, calls, state = fake_factory(
            clients=['id | user @ Blox Fruits (place=123)'],
            inspections=['ERROR: runtime exception'])
        result = await probe_bridge(CFG, target_place=123, target_universe=456, timeout=5, client_factory=factory)
        self.assertEqual(result['reason'], 'inspection_handler_error')
        self.assertEqual(result['inspection_attempts'], 2)
        self.assertFalse(result['bridge_ready'])
        self.assertNotIn('runtime exception', str(result))

if __name__ == '__main__':
    unittest.main()
