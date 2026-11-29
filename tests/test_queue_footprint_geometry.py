"""Regression tests for near-pad / not-on-pad contradictions."""
import unittest
from unittest.mock import patch
from auto_queue import QUEUE_LUA, ACTIVATION_LUA, parse_activation, describe_activation


class PadFootprintGeometryTests(unittest.TestCase):
    def test_rotated_pad_local_geometry_used_by_navigation_and_survey(self):
        self.assertIn('pad.CFrame:PointToObjectSpace(worldPosition)', QUEUE_LUA)
        self.assertIn('pad.CFrame:PointToObjectSpace(r.Position)', ACTIVATION_LUA)
        self.assertNotIn('math.abs(d.X)<pad.Size.X/2+2', ACTIVATION_LUA)
        self.assertNotIn('horizontal<math.max(1.5,math.min(pad.Size.X,pad.Size.Z)/2)', QUEUE_LUA)
        self.assertIn('local overPad,insideXZ,validHeight,edgeGap=padFootprint(r.Position)', QUEUE_LUA)
        self.assertIn('if os.clock()-footprintSince>=0.9', QUEUE_LUA)

    def test_on_pad_not_equated_with_queue_activated(self):
        self.assertIn("state.status='activation-unconfirmed'", QUEUE_LUA)
        self.assertIn("state.offPadSamples<=2", QUEUE_LUA)
        self.assertIn('currentHum:MoveTo(dest)', QUEUE_LUA)
        self.assertNotIn(':FireServer(', QUEUE_LUA)
        self.assertIn('state.offPadSamples=0', QUEUE_LUA)

    def test_geometry_diagnostic_backward_compatible(self):
        old = 'SB_QUEUE_ACTIVATION:4~0~0~4~0~1~1~0~PLAY^0^Poff:Rejoin:Moon:ScreenFace:24'
        new = 'SB_QUEUE_ACTIVATION:4~0~0~4~0~1~1~0~PLAY^0^G:8:0:35:5:5|Poff:Rejoin:Moon:ScreenFace:24'
        with patch('game_intelligence.client_values', return_value=[old]):
            self.assertNotIn('pad-local geometry', describe_activation(parse_activation('response')))
        with patch('game_intelligence.client_values', return_value=[new]):
            info = parse_activation('response')
            self.assertEqual(info['over_pad'], 0)
            self.assertIn('8/0/35/5/5', describe_activation(info))
            self.assertIn('Rejoin', describe_activation(info))


if __name__ == '__main__':
    unittest.main()
