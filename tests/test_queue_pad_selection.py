"""Regression checks for deterministic, safety-constrained lobby pad selection."""
import unittest
from auto_queue import QUEUE_LUA

class PadSelectionTests(unittest.TestCase):
    def test_multiple_public_pads_do_not_force_ambiguity_failure(self):
        self.assertNotIn("return 'SB_QUEUE_START:ambiguous-pads'", QUEUE_LUA)
        self.assertIn('a.dist<b.dist', QUEUE_LUA)
    def test_reservations_and_purchases_are_excluded(self):
        for word in ('reserved','private','purchase','vip','friends only'):
            self.assertIn(word, QUEUE_LUA)
        self.assertIn('if prohibited(sign.text) then return nil end',QUEUE_LUA)
    def test_only_walks_and_verifies_actual_teleport_later(self):
        self.assertIn('h:MoveTo(dest)',QUEUE_LUA)
        self.assertIn('state.status=\'on-pad\'',QUEUE_LUA)
        self.assertNotIn('TeleportService',QUEUE_LUA)
        self.assertNotIn(':FireServer(',QUEUE_LUA)
    def test_can_use_separate_sign_geometry(self):
        self.assertIn("FindFirstAncestorWhichIsA('SurfaceGui')", QUEUE_LUA)
        self.assertIn('sign.pos',QUEUE_LUA)

if __name__=='__main__': unittest.main()
