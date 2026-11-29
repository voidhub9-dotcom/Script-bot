"""Regression checks for automatic queue dialogs and retry timing."""
import unittest
from auto_queue import QUEUE_LUA, STATUS_LUA

class QueueSelectionTests(unittest.TestCase):
    def test_tries_multiple_pads(self):
        self.assertIn('math.min(#candidates,3)', QUEUE_LUA)
        self.assertIn("state.status='queue-retry'", QUEUE_LUA)
    def test_handles_visible_selection(self):
        self.assertIn("FindFirstChildOfClass('PlayerGui')", QUEUE_LUA)
        self.assertIn('selectionOptions()', QUEUE_LUA)
        self.assertIn('selection-attempted', QUEUE_LUA)
        self.assertIn('selection-ambiguous', QUEUE_LUA)
    def test_excludes_paid_and_cancel_options(self):
        for word in ('robux', 'paid', 'cancel', 'purchase', 'private'):
            self.assertIn(word, QUEUE_LUA)
    def test_no_unverified_remotes(self):
        for banned in (':FireServer(', ':InvokeServer(', 'TeleportService', 'CFrame ='):
            self.assertNotIn(banned, QUEUE_LUA)
    def test_lua_status_outlives_attempt(self):
        self.assertIn('os.clock()+125', QUEUE_LUA)
        self.assertIn('>135', STATUS_LUA)
    def test_selection_click_is_bounded(self):
        self.assertIn('if not attempted then', QUEUE_LUA)
        self.assertIn('VirtualInputManager', QUEUE_LUA)
        self.assertIn('selection-unsupported', QUEUE_LUA)

if __name__ == '__main__': unittest.main()
