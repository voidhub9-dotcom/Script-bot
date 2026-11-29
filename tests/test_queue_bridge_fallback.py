"""Regression coverage for deployed MCP bridges without a tool called execute."""
import unittest
from unittest.mock import AsyncMock, patch
from pipeline import Pipeline
from roblox import GameRef

class DataCodeBridge:
    def __init__(self):
        self.tool_defs = {'get-data-by-code': {'inputSchema': {'properties': {'code': {'type':'string'}}}}}
        self.calls = []
    def find_tool(self, *names):
        return next((n for n in names if n in self.tool_defs), None)
    def arg_key(self, tool, *names):
        return next((n for n in names if n in self.tool_defs[tool]['inputSchema']['properties']), None) if tool else None
    async def call_tool(self, tool, args):
        self.calls.append((tool,args))
        if 'SB_QUEUE_PROBE:' in args['code']:
            return 'SB_QUEUE_PROBE:ready' if 'not-visible' in args['code'] else 'SB_QUEUE_PROBE:written'
        if 'SB_QUEUE_SNAP:' in args['code']: return 'SB_QUEUE_SNAP:ready'
        return 'SB_QUEUE_START:moving' if 'SB_QUEUE_START:' in args['code'] else 'SB_QUEUE_STATUS:moving'

class QueueBridgeFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_data_code_only_bridge_can_start_queue(self):
        pipe=object.__new__(Pipeline)
        pipe._select_client=AsyncMock(return_value=True)
        pipe._live_identity=AsyncMock(return_value=(222,777))
        bridge=DataCodeBridge()
        ref=GameRef(place_id=111,universe_id=777)
        with patch('pipeline.asyncio.sleep', new_callable=AsyncMock):
            result=await pipe._auto_enter_gameplay(bridge,ref,[],max_wait=6)
        self.assertTrue(result)
        self.assertEqual(ref.place_id,222)
        self.assertEqual(bridge.calls[0][0],'get-data-by-code')
        self.assertIn('SB_QUEUE_PROBE:', bridge.calls[0][1]['code'])
    async def test_recovers_universe_only_from_exact_lobby(self):
        pipe=object.__new__(Pipeline)
        pipe._select_client=AsyncMock(return_value=True)
        pipe._live_identity=AsyncMock(side_effect=[(111,777),(222,777)])
        ref=GameRef(place_id=111,universe_id=None)
        with patch('pipeline.asyncio.sleep', new_callable=AsyncMock):
            result=await pipe._auto_enter_gameplay(DataCodeBridge(),ref,[],max_wait=6)
        self.assertTrue(result)
        self.assertEqual(ref.universe_id,777)
    async def test_does_not_trust_other_place_without_universe(self):
        pipe=object.__new__(Pipeline)
        pipe._live_identity=AsyncMock(return_value=(222,777))
        warnings=[]
        result=await pipe._auto_enter_gameplay(DataCodeBridge(),GameRef(place_id=111),warnings)
        self.assertFalse(result)
        self.assertIn('could not verify universe', warnings[0])
    async def test_missing_code_tool_reports_precise_reason(self):
        pipe=object.__new__(Pipeline)
        class Empty:
            tool_defs={}
            def find_tool(self,*names): return None
        warnings=[]
        result=await pipe._auto_enter_gameplay(Empty(),GameRef(place_id=111,universe_id=777),warnings)
        self.assertFalse(result)
        self.assertIn('no Lua code execution tool',warnings[0])

if __name__=='__main__': unittest.main()
