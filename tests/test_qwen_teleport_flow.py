import unittest
from auto_queue import (QUEUE_LUA, QUEUE_UI_CANDIDATES_LUA,
                        parse_ui_candidates, parse_ui_choice)

class QwenTeleportFlowTests(unittest.TestCase):
    def test_local_pad_snap_is_observed_and_bounded(self):
        self.assertIn('allowLocalSnap', QUEUE_LUA)
        self.assertIn('<=100', QUEUE_LUA)
        self.assertIn('root.CFrame=CFrame.new(dest)', QUEUE_LUA)
        self.assertNotIn('TeleportService', QUEUE_LUA)
        self.assertNotIn(':FireServer(', QUEUE_LUA)
    def test_dynamic_menu_awaits_choice(self):
        self.assertIn("return 'selection-awaiting'", QUEUE_LUA)
        self.assertIn('state.selectionChoice', QUEUE_LUA)
        self.assertIn('SB_QUEUE_UI:', QUEUE_UI_CANDIDATES_LUA)
    def test_ui_inventory(self):
        a='SB_QUEUE_UI:1~Solo~Players.LocalPlayer.PlayerGui.Queue.Solo|2~Join~Players.LocalPlayer.PlayerGui.Queue.Join'
        self.assertEqual(len(parse_ui_candidates(a)),2)
        self.assertEqual(parse_ui_candidates(a)[0]['label'],'Solo')
        self.assertEqual(parse_ui_candidates('SB_QUEUE_UI:none'),[])
    def test_strict_qwen_choice(self):
        self.assertEqual(parse_ui_choice('{"option_index":2}',2),2)
        for bad in ('{"option_index":3}', '{"option_index":true}', '{"option_index":1,"script":"x"}', '{"option_index":null}', 'click 1'):
            self.assertIsNone(parse_ui_choice(bad,2))

if __name__=='__main__': unittest.main()
