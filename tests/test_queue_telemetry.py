import unittest
from unittest.mock import patch
from auto_queue import parse_diagnostics, describe_diagnostics, DIAG_LUA, QUEUE_LUA

class QueueTelemetryTests(unittest.TestCase):
    def test_diagnostics_parse(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_DIAG:timeout~PublicPlay~3~2~0~1~4~128']):
            parsed=parse_diagnostics('bridge data')
        self.assertEqual(parsed['arrivals'],2)
        self.assertIn('not activated', describe_diagnostics(parsed))

    def test_no_arrival(self):
        self.assertIn('never reached', describe_diagnostics(dict(status='timeout',target='Play',attempts=2,arrivals=0,selections=0,ui_options=0,distance=14,elapsed=100)))

    def test_ui_selection_attempt(self):
        self.assertIn('no verified teleport',describe_diagnostics(dict(status='timeout',target='Play',attempts=2,arrivals=2,selections=1,ui_options=1,distance=0,elapsed=100)))

    def test_invalid_data(self):
        with patch('game_intelligence.client_values', return_value=['SB_QUEUE_DIAG:timeout~pad~1~1~0~1~bad~100']):
            self.assertIsNone(parse_diagnostics('x'))

    def test_lua_instrumentation(self):
        self.assertIn('state.arrivals=state.arrivals+1',QUEUE_LUA)
        self.assertIn('state.uiCandidates=math.max',QUEUE_LUA)
        self.assertIn('SB_QUEUE_DIAG:',DIAG_LUA)

if __name__ == '__main__': unittest.main()
