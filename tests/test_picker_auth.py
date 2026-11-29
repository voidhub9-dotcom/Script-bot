"""The picker may only proceed for the current selection or a proven same game."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import discord_app  # noqa: E402
from store import Store, new_session, record_place_universe  # noqa: E402


class _Response:
    def __init__(self):
        self.sent = []

    async def send_message(self, *args, **kwargs):
        self.sent.append(str(args[0]) if args else "")


class _Interaction:
    def __init__(self, user_id):
        self.user = type("User", (), {"id": user_id})()
        self.response = _Response()


class _Bot:
    def __init__(self, store):
        self.store = store


def _view(store, owner_id, place_id, request_id):
    view = object.__new__(discord_app.FeaturePickerView)
    view.bot = _Bot(store)
    view.owner_id = owner_id
    view.place_id = place_id
    view.request_id = request_id
    return view


class PickerAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)
        self.selected = self.store.select_game(new_session(1, 2, "Moon", 101))
        self.request_id = str(self.selected["requestId"])

    def tearDown(self):
        self.tmp.cleanup()

    async def test_exact_place_is_authorized(self):
        view = _view(self.store, 42, 101, self.request_id)
        self.assertTrue(await view._authorized(_Interaction(42)))

    async def test_proven_gameplay_place_is_authorized(self):
        record_place_universe(self.tmp.name, {101: 9001, 202: 9001})
        view = _view(self.store, 42, 202, self.request_id)
        interaction = _Interaction(42)
        self.assertTrue(await view._authorized(interaction))
        self.assertEqual(interaction.response.sent, [])

    async def test_unproven_place_is_refused(self):
        view = _view(self.store, 42, 303, self.request_id)
        interaction = _Interaction(42)
        self.assertFalse(await view._authorized(interaction))
        self.assertIn("selected game changed", interaction.response.sent[-1])

    async def test_recorded_but_different_game_is_refused(self):
        record_place_universe(self.tmp.name, {101: 9001, 303: 9002})
        view = _view(self.store, 42, 303, self.request_id)
        self.assertFalse(await view._authorized(_Interaction(42)))

    async def test_stale_request_id_is_refused_even_within_family(self):
        record_place_universe(self.tmp.name, {101: 9001, 202: 9001})
        view = _view(self.store, 42, 202, "superseded")
        interaction = _Interaction(42)
        self.assertFalse(await view._authorized(interaction))
        self.assertIn("scan again", interaction.response.sent[-1])

    async def test_other_user_is_refused(self):
        view = _view(self.store, 42, 101, self.request_id)
        interaction = _Interaction(7)
        self.assertFalse(await view._authorized(interaction))
        self.assertIn("another user", interaction.response.sent[-1])


if __name__ == "__main__":
    unittest.main()
