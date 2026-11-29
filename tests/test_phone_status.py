"""Phone status never confuses selected game with a connected executor."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phone_status import describe
from store import Store, new_session, record_place_universe

NOW = datetime(2026, 11, 8, 15, 0, tzinfo=timezone.utc)

class StatusTests(unittest.TestCase):
    def test_no_selection(self):
        message, ok = describe(None, None, now=NOW)
        self.assertFalse(ok)
        self.assertIn('No game selected', message)

    def test_wrong_game_and_stale_stay_disconnected(self):
        sel = {'placeId': 202, 'requestId':'new'}
        seen = {'requestId':'new', 'placeId':202, 'connected': False,
                'observedPlaceIds':[101], 'observedAt':'2026-11-08T14:59:30Z'}
        message, ok = describe(sel, seen, now=NOW)
        self.assertFalse(ok)
        self.assertIn('101',message)
        self.assertIn('Waiting for UGPhone', message)
        seen['connected'] = True
        seen['observedPlaceIds'] = [202]
        seen['observedAt'] = '2026-11-08T14:55:00Z'
        message, ok = describe(sel, seen, now=NOW)
        self.assertFalse(ok)
        self.assertIn('stale',message)

    def test_request_mismatch(self):
        sel = {'placeId': 202, 'requestId':'new'}
        seen = {'requestId':'old', 'placeId':202,'connected': True,
                'observedPlaceIds':[202], 'observedAt':'2026-11-08T14:59:30Z'}
        message, ok = describe(sel,seen,now=NOW)
        self.assertFalse(ok)
        self.assertIn('older',message)

    def test_properly_connected(self):
        sel = {'placeId': 202,'requestId':'new'}
        seen = {'requestId':'new', 'placeId':202,'connected':True,
                'observedPlaceIds':[202], 'observedAt':'2026-11-08T14:59:30Z'}
        message, ok = describe(sel,seen,now=NOW)
        self.assertTrue(ok)
        self.assertIn('Ready for verification', message)

    def test_same_universe_gameplay_place_is_connected(self):
        sel = {'placeId': 202,'requestId':'new'}
        seen = {'requestId':'new', 'placeId':202,'connected':True,'universeMatch':True,
                'observedPlaceIds':[303], 'observedAt':'2026-11-08T14:59:30Z'}
        message, ok = describe(sel,seen,now=NOW)
        self.assertTrue(ok)
        self.assertIn('same game', message)

    def test_universe_match_without_connected_flag_stays_pending(self):
        sel = {'placeId': 202,'requestId':'new'}
        seen = {'requestId':'new', 'placeId':202,'connected':False,'universeMatch':True,
                'observedPlaceIds':[303], 'observedAt':'2026-11-08T14:59:30Z'}
        message, ok = describe(sel,seen,now=NOW)
        self.assertFalse(ok)

    def test_store_marks_universe_match_connected(self):
        with tempfile.TemporaryDirectory() as td:
            store = Store(td)
            sel = store.select_game(new_session(1,2,'test',202))
            store.record_game_presence(sel,{303},universe_match=True)
            seen = store.load_game_presence()
            self.assertTrue(seen['connected'])
            self.assertTrue(seen['universeMatch'])
            self.assertEqual(seen['observedPlaceIds'],[303])

    def test_place_family_links_lobby_and_gameplay(self):
        with tempfile.TemporaryDirectory() as td:
            store = Store(td)
            # Unproven places are never treated as the same game.
            self.assertFalse(store.same_place_family(101, 202))
            self.assertTrue(store.same_place_family(101, 101))
            record_place_universe(td, {101: 9001, 202: 9001})
            self.assertTrue(store.same_place_family(101, 202))
            self.assertFalse(store.same_place_family(101, 303))
            record_place_universe(td, {303: 9002})
            self.assertFalse(store.same_place_family(101, 303))
            # Unreadable cache degrades to "unknown", never to "same game".
            (Path(td)/'place-universe.json').write_text('{invalid')
            self.assertFalse(store.same_place_family(101, 202))

    def test_store_bad_heartbeat_does_not_raise(self):
        with tempfile.TemporaryDirectory() as td:
            store = Store(td)
            self.assertIsNone(store.load_game_presence())
            (Path(td)/'game-presence.json').write_text('{invalid')
            self.assertIsNone(store.load_game_presence())
            sel = store.select_game(new_session(1,2,'test',202))
            store.record_game_presence(sel,{101})
            self.assertEqual(store.load_game_presence()['observedPlaceIds'],[101])

if __name__ == '__main__':unittest.main()
