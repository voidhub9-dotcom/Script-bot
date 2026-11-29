import unittest
from auto_queue import QUEUE_LUA, QUEUE_CANDIDATES_LUA, parse_candidates, describe_activation

class QueueTouchEligibilityTest(unittest.TestCase):
    def test_non_touch_surface_needs_public_play_sign(self):
        for source in (QUEUE_LUA, QUEUE_CANDIDATES_LUA):
            self.assertIn("if not part:IsA('BasePart') then return nil end", source)
            self.assertIn('if not part.CanTouch and not signPlay then return nil end', source)
            self.assertIn('if part.CanTouch then s=s+6 end', source)
            self.assertNotIn("if not part:IsA('BasePart') or not part.CanTouch then return nil end", source)
    def test_no_touch_candidate_marker(self):
        self.assertIn('no-public-play-surface', QUEUE_LUA)
        self.assertIn('no-public-play-surface', QUEUE_CANDIDATES_LUA)
        self.assertEqual(parse_candidates('SB_QUEUE_CANDIDATES:no-public-play-surface'),[])
        self.assertEqual(parse_candidates('SB_QUEUE_CANDIDATES:no-touch-capable-public-pad'),[])
    def test_disabled_prompts_and_no_touch(self):
        info=dict(prompts=4, click_detectors=0, touch_transmitters=0, world_guis=4,
                  can_touch=0, can_collide=1, anchored=1, over_pad=1,
                  labels=['PAD 1','PLAY','STEP ON TO START A MOON'],nearby_touch=0,
                  interactions=['Poff:Rejoin crew moon:Live moon:ScreenFace:10'])
        description=describe_activation(info)
        self.assertIn('surveyed prompts are disabled',description)
        self.assertIn('No queue activation was observed',description)

if __name__=='__main__': unittest.main()
