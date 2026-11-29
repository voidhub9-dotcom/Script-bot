import unittest
from auto_queue import QUEUE_LUA, describe_diagnostics
from pathlib import Path

class QueuePromptActivationTests(unittest.TestCase):
    def test_world_prompt_constrained(self):
        self.assertIn("o:IsA('ProximityPrompt') and o.Enabled", QUEUE_LUA)
        self.assertIn('not prohibited(label)', QUEUE_LUA)
        self.assertIn('prompt:InputHoldBegin()', QUEUE_LUA)
        self.assertIn('prompt:InputHoldEnd()', QUEUE_LUA)
        self.assertIn("return 'prompt-ambiguous'", QUEUE_LUA)
        self.assertNotIn(':FireServer(', QUEUE_LUA)
    def test_reached_pad_not_abandoned_for_new_pad(self):
        self.assertIn("state.status='activation-unconfirmed'", QUEUE_LUA)
        self.assertIn('if arrived and g.SBQueueV1==state', QUEUE_LUA)
    def test_pipeline_terminal_states(self):
        pipeline=Path(__file__).resolve().parents[1].joinpath('pipeline.py').read_text()
        self.assertIn("'activation-unconfirmed'",pipeline)
        self.assertIn("'prompt-ambiguous'",pipeline)
    def test_clear_diagnostics(self):
        status=dict(status='activation-unconfirmed', target='Pad', attempts=1,arrivals=1,
                    ui_options=0,selections=0,distance=2,elapsed=35,stalls=0)
        self.assertIn('Reached a pad', describe_diagnostics(status))
