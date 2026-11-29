"""Regression: restore historical bounded repositioning without bypassing verification."""
import os
import unittest
from unittest.mock import patch
from config import Config
from auto_queue import QUEUE_LUA
from pipeline import Pipeline

class CompatibilityModeTests(unittest.TestCase):
    def test_default_matches_original_november_10_behavior(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(Config.from_env().queue_allow_local_snap)

    def test_can_opt_out(self):
        with patch.dict(os.environ, {'AUTO_QUEUE_ALLOW_LOCAL_SNAP': '0'}, clear=True):
            self.assertFalse(Config.from_env().queue_allow_local_snap)

    def test_original_bounded_local_reposition_still_present(self):
        self.assertIn('allowLocalSnap and i==1', QUEUE_LUA)
        self.assertIn('(root.Position-pad.Position).Magnitude<=100', QUEUE_LUA)
        self.assertIn('root.CFrame=CFrame.new(dest)', QUEUE_LUA)

    def test_verification_not_bypassed(self):
        import inspect
        source=inspect.getsource(Pipeline._auto_enter_gameplay)
        self.assertIn('identity[1] == int(ref.universe_id)', source)
        self.assertIn('identity[0] != original', source)
        self.assertIn('SBQueueAllowLocalSnap', source)
        self.assertNotIn('return True #', source)

if __name__=='__main__': unittest.main()
