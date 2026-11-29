"""Deterministic two-game handoff and timeout regressions, no Discord needed."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, new_session
from game_switch import SwitchTimeout, SwitchSuperseded, wait_for_switch


class StoreSwitchTests(unittest.TestCase):
    def test_two_game_sequence_and_idempotency(self):
        with tempfile.TemporaryDirectory() as root:
            s = Store(root)
            a, b = new_session(1,11,'A',101), new_session(1,22,'B',202)
            one = s.select_game(a)
            s.save_session(b)  # background save cannot change the selection
            self.assertEqual(s.load_selected()['placeId'],101)
            repeated = s.select_game(a)
            self.assertEqual(one['requestId'], repeated['requestId'])
            two = s.select_game(b)
            self.assertEqual(two['placeId'], 202)
            self.assertNotEqual(two['requestId'], one['requestId'])
            three = s.select_game(a)
            self.assertNotEqual(three['requestId'], one['requestId'])

    def test_presence_acknowledges_only_observed_target(self):
        with tempfile.TemporaryDirectory() as root:
            s=Store(root)
            sel=s.select_game(new_session(1,11,'A',101))
            s.record_game_presence(sel,{202})
            p=json.loads((Path(root)/'game-presence.json').read_text())
            self.assertFalse(p['connected'])
            self.assertEqual(p['observedPlaceIds'],[202])
            s.record_game_presence(sel,{101})
            p=json.loads((Path(root)/'game-presence.json').read_text())
            self.assertTrue(p['connected'])
            self.assertEqual(p['requestId'],sel['requestId'])

    def test_never_fabricates_selection(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(Store(root).load_selected())


class AsyncSwitchTests(unittest.IsolatedAsyncioTestCase):
    async def test_switch_from_A_to_B_after_phone_poll(self):
        selected={'placeId':202,'requestId':'req2'}
        n=[0]
        seen=[]
        async def places():
            n[0]+=1
            return {101} if n[0]<3 else {202}
        async def stage(s): seen.append(s)
        await wait_for_switch(202,'req2',lambda:selected,places,
                              timeout=1,interval=.01,on_stage=stage)
        self.assertEqual(n[0],3)
        self.assertIn('Continuing',seen[-1])
        self.assertTrue(any('No AI credits' in s for s in seen))

    async def test_superseded_request_cannot_proceed(self):
        state={'placeId':202,'requestId':'req2'}
        async def places():
            state['placeId']=303
            state['requestId']='req3'
            return {101}
        with self.assertRaises(SwitchSuperseded):
            await wait_for_switch(202,'req2',lambda:state,places,
                                  timeout=.1,interval=.01)

    async def test_adb_fallback_is_called_only_once(self):
        attempts=[]
        async def places(): return {101}
        async def retry(target):
            attempts.append(target)
            return False, 'device offline'
        with self.assertRaises(SwitchTimeout):
            await wait_for_switch(202,'req2',lambda:{'placeId':202,'requestId':'req2'},
                                  places,timeout=.07,interval=.01,
                                  on_retry=retry,retry_after=.02)
        self.assertEqual(attempts,[202])

    async def test_still_in_old_game_times_out_before_ai(self):
        async def places(): return {101}
        with self.assertRaises(SwitchTimeout) as cm:
            await wait_for_switch(202,'req2',lambda:{'placeId':202,'requestId':'req2'},
                                  places,timeout=.04,interval=.01)
        self.assertIn('No model request was made',str(cm.exception))

    async def test_same_universe_gameplay_place_continues(self):
        seen=[]
        async def places(): return {202}
        async def same_game(place): return place==202
        async def stage(text): seen.append(text)
        await wait_for_switch(101,'req1',lambda:{'placeId':101,'requestId':'req1'},
                              places,timeout=.2,interval=.01,
                              same_game=same_game,on_stage=stage)
        self.assertTrue(any('same game universe' in s for s in seen))

    async def test_unrelated_place_still_times_out(self):
        async def places(): return {303}
        async def same_game(place): return False
        with self.assertRaises(SwitchTimeout) as cm:
            await wait_for_switch(101,'req1',lambda:{'placeId':101,'requestId':'req1'},
                                  places,timeout=.05,interval=.01,same_game=same_game)
        self.assertIn('No model request was made',str(cm.exception))

    async def test_same_game_lookup_failure_never_confirms(self):
        async def places(): return {303}
        async def same_game(place): raise OSError('lookup down')
        with self.assertRaises(SwitchTimeout):
            await wait_for_switch(101,'req1',lambda:{'placeId':101,'requestId':'req1'},
                                  places,timeout=.05,interval=.01,same_game=same_game)



if __name__=='__main__':unittest.main()
