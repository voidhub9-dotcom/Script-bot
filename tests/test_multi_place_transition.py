"""Lobby-to-gameplay teleport regression tests (no live Roblox required)."""
import unittest
from unittest.mock import AsyncMock

from pipeline import Pipeline
from roblox import GameRef


class FakeBridge:
    def __init__(self, place=999, universe=77, selected='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'):
        self.place, self.universe, self.selected = place, universe, selected
        self.selection = None
        self.calls = []

    def find_tool(self, *names):
        return names[0]

    def arg_key(self, *args):
        return 'code' if args[0] == 'get-data-by-code' else 'clientId'

    async def call_tool(self, tool, payload):
        self.calls.append((tool, payload))
        if tool == 'set-active-client':
            self.selection = payload['clientId']
            return 'ok'
        if 'SB_LIVE_PLACE' in str(payload):
            return f'[client={self.selected} job=123] \nSB_LIVE_PLACE:{self.place}:{self.universe}'
        if 'game.PlaceId' in str(payload):
            return f'[client={self.selected} job=123] \n"{self.place},{self.universe}"'
        return ''


class TestTransition(unittest.IsolatedAsyncioTestCase):
    async def test_live_place_is_bound_to_universe(self):
        pipe = object.__new__(Pipeline)
        mcp = FakeBridge(place=222, universe=77)
        ref = GameRef(place_id=111, universe_id=77, name='Test Game')
        warnings = []
        self.assertTrue(await pipe._adopt_live_place(mcp, ref, warnings))
        self.assertEqual(ref.place_id, 222)
        self.assertIn('111 -> live gameplay place 222', warnings[0])

    async def test_reject_cross_universe(self):
        pipe = object.__new__(Pipeline)
        mcp = FakeBridge(place=222, universe=88)
        ref = GameRef(place_id=111, universe_id=77)
        self.assertFalse(await pipe._adopt_live_place(mcp, ref, []))
        self.assertEqual(ref.place_id, 111)

    async def test_refuse_unverified_universe(self):
        pipe = object.__new__(Pipeline)
        mcp = FakeBridge(place=222, universe=77)
        ref = GameRef(place_id=111)
        self.assertFalse(await pipe._adopt_live_place(mcp, ref, []))

    async def test_sibling_client_can_be_selected(self):
        pipe = object.__new__(Pipeline)
        mcp = FakeBridge(place=222, universe=77)
        pipe._safe = AsyncMock(return_value=f'{mcp.selected} | player@server(place=222)')
        ref = GameRef(place_id=111, universe_id=77)
        warnings=[]
        self.assertTrue(await pipe._select_client(mcp, ref, warnings))
        self.assertEqual(mcp.selection, mcp.selected)

    async def test_sibling_other_universe_not_selected(self):
        pipe = object.__new__(Pipeline)
        mcp = FakeBridge(place=222, universe=88)
        pipe._safe = AsyncMock(return_value=f'{mcp.selected} | player@server(place=222)')
        ref = GameRef(place_id=111, universe_id=77)
        self.assertFalse(await pipe._select_client(mcp, ref, []))

    def test_lobby_pattern(self):
        p = object.__new__(Pipeline)
        self.assertTrue(p._looks_like_lobby({'records':[
            {'name':'LobbyPads_OpenMenu'}, {'name':'Lobby_Shop_Open'}]}))
        self.assertFalse(p._looks_like_lobby({'records':[
            {'name':'AutoUpgrade'}, {'name':'SweepDust'}]}))


if __name__ == '__main__':
    unittest.main()
