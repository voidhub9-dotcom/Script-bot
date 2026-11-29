"""Offline regression tests for the phone's explicit game target."""
import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, new_session

class SelectedGameTests(unittest.TestCase):
    def test_explicit_selection_survives_other_session_updates(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            first = new_session(1, 11, 'First', 1234, 5678)
            second = new_session(1, 22, 'Second', 9999, 8888)
            store.save_session(first)
            store.save_session(second)
            store.select_game(first)
            store.save_session(second)
            selected = json.loads((Path(tmp) / 'selected-game.json').read_text())
            self.assertEqual(selected['placeId'], 1234)
            self.assertEqual(selected['universeId'], 5678)
            self.assertEqual(selected['channelId'], '11')
            store.select_game(second)
            self.assertEqual(json.loads((Path(tmp) / 'selected-game.json').read_text())['placeId'], 9999)

    def test_invalid_place_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                Store(tmp).select_game({'place_id': 0})

if __name__ == '__main__':
    unittest.main()
