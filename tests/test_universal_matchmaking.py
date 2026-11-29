"""Checks for generic menu handling that must not regress to Moon-only logic."""
import unittest
from auto_queue import QUEUE_LUA, QUEUE_UI_CANDIDATES_LUA, parse_ui_choice

class UniversalMatchmakingTests(unittest.TestCase):
    def test_generic_categories_present(self):
        for kind in ('party','slot','difficulty','map','confirm'):
            self.assertIn(kind, QUEUE_LUA)
        self.assertIn('local function dialogContext(pg)', QUEUE_LUA)
        self.assertIn('local function optionKind(words,context)', QUEUE_LUA)
    def test_untrusted_actions_blocked(self):
        for phrase in ('robux','vip','private','overwrite','delete','purchase'):
            self.assertIn(phrase, QUEUE_LUA)
        self.assertIn("contains(dialogText,'no saved moon yet')", QUEUE_LUA)
        self.assertIn("contains(full,'empty')", QUEUE_LUA)
    def test_no_remote_calls(self):
        self.assertNotIn(':FireServer(', QUEUE_LUA)
        self.assertNotIn(':InvokeServer(', QUEUE_LUA)
    def test_rescan_and_bounded_steps(self):
        self.assertIn('local options=selectionOptions()', QUEUE_LUA)
        self.assertIn('state.stageHistory[phase]=true', QUEUE_LUA)
        self.assertIn('state.selectionAttempts>=7', QUEUE_LUA)
        self.assertIn('state.lastClickPath==path', QUEUE_LUA)
    def test_qwen_can_see_nested_button_label(self):
        self.assertIn('list[i].label', QUEUE_UI_CANDIDATES_LUA)
        self.assertIsNone(parse_ui_choice('{"option_index":0}', 3))
        self.assertEqual(parse_ui_choice('{"option_index":2}', 3), 2)

if __name__=='__main__': unittest.main()
