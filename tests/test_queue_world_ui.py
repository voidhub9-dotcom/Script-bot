import unittest
from unittest.mock import patch
from auto_queue import WORLD_UI_LUA, parse_world_ui, describe_world_ui, QUEUE_LUA
from config import Config


class WorldQueueInspection(unittest.TestCase):
    def test_readonly_world_gui_survey(self):
        self.assertIn("o:IsA('SurfaceGui')", WORLD_UI_LUA)
        self.assertIn("b:IsA('GuiButton')", WORLD_UI_LUA)
        self.assertIn('s.targetPart', WORLD_UI_LUA)
        self.assertNotIn(':FireServer(', WORLD_UI_LUA)
        self.assertNotIn(':SendMouseButtonEvent', WORLD_UI_LUA)
        self.assertNotIn('InputHoldBegin', WORLD_UI_LUA)

    def test_visible_world_buttons_reported_not_activated(self):
        with patch('game_intelligence.client_values', return_value=[
            'SB_QUEUE_WORLD:4~0~2~0~1~3^Play|Solo']):
            info = parse_world_ui('bridge')
        self.assertEqual(info['player_gui_world_buttons'], 2)
        self.assertEqual(info['distant_disabled_prompts'], 3)
        self.assertIn('no unverified action was clicked', describe_world_ui(info))

    def test_world_signs_not_treated_as_clickable(self):
        with patch('game_intelligence.client_values', return_value=[
            'SB_QUEUE_WORLD:4~0~0~0~1~3^']):
            info = parse_world_ui('bridge')
        self.assertIn('No active world-space queue button', describe_world_ui(info))

    def test_invalid_bounded_response_fails_closed(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_WORLD:1000~1~0~0~0~0^']):
            self.assertIsNone(parse_world_ui('bridge'))
        self.assertIsNone(parse_world_ui('not an actual response'))

    def test_legacy_movement_default(self):
        self.assertTrue(Config().queue_allow_local_snap)
        self.assertIn('if allowLocalSnap and i==1', QUEUE_LUA)


if __name__ == '__main__':
    unittest.main()
