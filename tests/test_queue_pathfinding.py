import unittest
from unittest.mock import patch
from auto_queue import QUEUE_LUA, DIAG_LUA, parse_diagnostics, describe_diagnostics

class QueuePathfindingTests(unittest.TestCase):
    def test_waypoint_navigation_and_bounded_replans(self):
        self.assertIn("PathfindingService", QUEUE_LUA)
        self.assertIn("candidate:ComputeAsync(from,dest)", QUEUE_LUA)
        self.assertIn("replans<2", QUEUE_LUA)
        self.assertIn("state.status='navigation-stalled'", QUEUE_LUA)
        self.assertNotIn(":FireServer(", QUEUE_LUA)
    def test_new_telemetry(self):
        payload='SB_QUEUE_DIAG:timeout~Pad~3~1~0~0~40~69~0~1~2~1'
        with patch('game_intelligence.client_values', return_value=[payload]):
            result=parse_diagnostics('response')
        self.assertEqual(result['path_failures'],1)
        self.assertEqual(result['replans'],2)
        self.assertEqual(result['stalls'],1)
        self.assertIn('Navigation stalled',describe_diagnostics(result))
    def test_old_telemetry(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_DIAG:timeout~Pad~3~1~0~0~40~69~0']):
            result=parse_diagnostics('response')
        self.assertEqual(result['stalls'],0)
