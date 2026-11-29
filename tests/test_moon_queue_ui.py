"""Regression checks for screenshot-grounded queue menu handling."""
import unittest
from auto_queue import QUEUE_LUA

class MoonQueueUITests(unittest.TestCase):
    def test_nested_text_is_used(self):
        self.assertIn('local function buttonWords(o)', QUEUE_LUA)
        self.assertIn("child:IsA('TextLabel')", QUEUE_LUA)
    def test_requires_screen_evidence(self):
        self.assertIn('moonDialogOpen(pg)', QUEUE_LUA)
        self.assertIn("'start a moon'", QUEUE_LUA)
        self.assertIn("'your moon'", QUEUE_LUA)
    def test_staged_solo_slot_create(self):
        self.assertIn("{'party','slot','difficulty','map','confirm'}", QUEUE_LUA)
        self.assertIn('state.stageHistory[phase]=true', QUEUE_LUA)
    def test_no_guessed_remote_calls(self):
        self.assertNotIn(':FireServer(', QUEUE_LUA)
        self.assertNotIn(':InvokeServer(', QUEUE_LUA)
    def test_remains_best_effort(self):
        self.assertIn('selection-unsupported', QUEUE_LUA)
        self.assertIn("return 'selection-awaiting'", QUEUE_LUA)

if __name__ == '__main__': unittest.main()
