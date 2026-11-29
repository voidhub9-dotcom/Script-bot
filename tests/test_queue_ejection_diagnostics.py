import unittest
from unittest.mock import patch
from auto_queue import QUEUE_LUA, DIAG_LUA, parse_diagnostics, describe_diagnostics

class QueueEjectionTests(unittest.TestCase):
    def test_pad_ejection_is_observable(self):
        self.assertIn("state.status='left-pad'", QUEUE_LUA)
        self.assertIn('attempt.lastDistance=state.lastDistance', QUEUE_LUA)
        self.assertIn('state.lostPad=state.lostPad+1', QUEUE_LUA)
        self.assertIn('n(s.lostPad)', DIAG_LUA)

    def test_new_telemetry_roundtrip(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_DIAG:timeout~Pad~3~1~0~0~40~69~1']):
            result = parse_diagnostics('response')
        self.assertEqual(result['lost_pad'], 1)
        self.assertIn('ejected', describe_diagnostics(result))

    def test_old_telemetry_is_compatible(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_DIAG:timeout~Pad~3~1~0~0~40~69']):
            result = parse_diagnostics('response')
        self.assertEqual(result['lost_pad'], 0)
        self.assertIn('last attempted pad was not', describe_diagnostics(result))
