"""Automatic lobby queue, no live bridge required."""
import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from auto_queue import parse_status, START_MARKER, STATUS_MARKER, QUEUE_LUA
from pipeline import Pipeline
from roblox import GameRef

class FakeMCP:
    def find_tool(self,*names): return names[0]
    def arg_key(self,*names): return 'code'
    async def call_tool(self, name, args):
        code = args.get('code','')
        if 'SB_QUEUE_PROBE:' in code:
            return 'SB_QUEUE_PROBE:ready' if 'not-visible' in code else 'SB_QUEUE_PROBE:written'
        if 'SB_QUEUE_SNAP:' in code: return 'SB_QUEUE_SNAP:ready'
        if 'SB_QUEUE_START:' in code: return 'SB_QUEUE_START:moving'
        return 'SB_QUEUE_STATUS:moving'

class QueueTests(unittest.IsolatedAsyncioTestCase):
    def test_markers(self):
        self.assertEqual(parse_status('[client=123]\nSB_QUEUE_START:no-confident-pad',START_MARKER),'no-confident-pad')
        self.assertEqual(parse_status('SB_QUEUE_STATUS:on-pad',STATUS_MARKER),'on-pad')
        self.assertIsNone(parse_status('ERROR: timeout',STATUS_MARKER))
    def test_no_remote_or_teleport_cheat(self):
        for banned in (':FireServer(', ':InvokeServer(', 'CFrame =', 'TeleportService'):
            self.assertNotIn(banned, QUEUE_LUA)
        self.assertIn('h:MoveTo(dest)',QUEUE_LUA)
    async def test_success_adopts_sibling_place(self):
        pipe=object.__new__(Pipeline)
        mcp=FakeMCP()
        pipe._select_client=AsyncMock(return_value=True)
        pipe._live_identity=AsyncMock(return_value=(222,77))
        ref=GameRef(place_id=111,universe_id=77)
        with patch('pipeline.asyncio.sleep', new_callable=AsyncMock):
            self.assertTrue(await pipe._auto_enter_gameplay(mcp,ref,[],max_wait=10))
        self.assertEqual(ref.place_id,222)
    async def test_other_universe_is_rejected(self):
        pipe=object.__new__(Pipeline)
        mcp=FakeMCP()
        pipe._select_client=AsyncMock(return_value=True)
        pipe._live_identity=AsyncMock(return_value=(222,88))
        ref=GameRef(place_id=111,universe_id=77)
        warnings=[]
        # force terminal status, avoiding the full deadline
        async def reply(tool,args):
            code=args.get('code','')
            if 'SB_QUEUE_PROBE:' in code:
                return 'SB_QUEUE_PROBE:ready' if 'not-visible' in code else 'SB_QUEUE_PROBE:written'
            if 'SB_QUEUE_SNAP:' in code: return 'SB_QUEUE_SNAP:ready'
            return 'SB_QUEUE_START:moving' if 'SB_QUEUE_START:' in code else 'SB_QUEUE_STATUS:character-lost'
        mcp.call_tool=reply
        with patch('pipeline.asyncio.sleep', new_callable=AsyncMock):
            self.assertFalse(await pipe._auto_enter_gameplay(mcp,ref,warnings,max_wait=5))
        self.assertEqual(ref.place_id,111)
    async def test_refuses_to_start_without_universe(self):
        pipe=object.__new__(Pipeline)
        self.assertFalse(await pipe._auto_enter_gameplay(FakeMCP(),GameRef(place_id=111),[]))

if __name__=='__main__': unittest.main()
