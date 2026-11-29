import unittest
from unittest.mock import patch
from auto_queue import ACTIVATION_LUA, parse_activation, describe_activation, QUEUE_LUA

class ActivationSurveyTest(unittest.TestCase):
    def test_scopes_to_selected_pad(self):
        self.assertIn('state.targetPart=pad', QUEUE_LUA)
        self.assertIn('local pad=s.targetPart', ACTIVATION_LUA)
        self.assertNotIn(':FireServer(', ACTIVATION_LUA)
    def test_parses_bounded_result(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_ACTIVATION:0~0~1~2~1~1~1~1~PLAY|Join']):
            info=parse_activation('bridge result')
        self.assertEqual(info['world_guis'],2)
        self.assertEqual(info['labels'],['PLAY','Join'])
        self.assertIn('World-space UI',describe_activation(info))
    def test_untrusted_or_truncated(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_ACTIVATION:2~0~0~1~5~1~1~1~bad']):
            self.assertIsNone(parse_activation('x'))
        self.assertIsNone(parse_activation('random no source'))
    def test_decorative_possible(self):
        info=dict(prompts=0,click_detectors=0,touch_transmitters=0,world_guis=0,can_touch=0,can_collide=1,anchored=1,over_pad=1,labels=[])
        self.assertIn('server-side position zone',describe_activation(info))
if __name__=='__main__': unittest.main()

class InteractionDetailTest(unittest.TestCase):
    def test_current_format_details(self):
        result='SB_QUEUE_ACTIVATION:4~0~0~4~0~1~1~1~PAD 1|PLAY|STEP ON TO START A MOON^2^Pon:Join:Moon:Trigger:4|Poff:Purchase:VIP:Gate:8|T:TouchZone:2'
        with patch('game_intelligence.client_values',return_value=[result]):
            info=parse_activation('bridge')
        self.assertEqual(info['nearby_touch'],2)
        self.assertEqual(len(info['interactions']),3)
        self.assertIn('Pon:Join',describe_activation(info))
        self.assertIn('nearby touch-enabled parts=2',describe_activation(info))
    def test_legacy_result_compatibility(self):
        with patch('game_intelligence.client_values',return_value=['SB_QUEUE_ACTIVATION:4~0~0~4~0~1~1~1~PLAY']):
            info=parse_activation('bridge')
        self.assertEqual(info['interactions'],[])
        self.assertEqual(info['nearby_touch'],0)
