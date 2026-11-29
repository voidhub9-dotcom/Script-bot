import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generation_guard import RepairProgress, SNOWY_SCAFFOLD
from pipeline import Pipeline, _script_issues, _retry_history
from config import Config
from roblox import GameRef

class GuardTests(unittest.TestCase):
    def test_repeated_nonconvergence_stops(self):
        p = RepairProgress()
        self.assertTrue(p.observe(['feature audit L128: Remote missing', 'unload hook missing']))
        self.assertTrue(p.observe(['feature audit L222: Remote missing', 'unload hook missing']))
        self.assertFalse(p.observe(['feature audit L333: Remote missing', 'unload hook missing']))

    def test_decreasing_blockers_resets_budget(self):
        p = RepairProgress()
        self.assertTrue(p.observe(['a', 'b', 'c']))
        self.assertTrue(p.observe(['a', 'b', 'c']))
        self.assertTrue(p.observe(['a']))
        self.assertTrue(p.observe(['a']))
        self.assertFalse(p.observe(['a']))

    def test_scaffold_has_lexically_scoped_window_and_hook(self):
        self.assertLess(SNOWY_SCAFFOLD.index('local win'), SNOWY_SCAFFOLD.index('local function unload'))
        self.assertIn('getgenv().SnowyStudiosUnload = unload', SNOWY_SCAFFOLD)
        self.assertIn('win = lib:Window', SNOWY_SCAFFOLD)
        self.assertIn('UI Settings', SNOWY_SCAFFOLD)

    def test_new_prompt_has_evidence_contract(self):
        p = Pipeline(Config(), object())
        msg = p._build_prompt(GameRef(place_id=123, name='Foo'), '', 'observed evidence')
        self.assertIn('Instance class', msg)
        self.assertIn('FIVE fully-wired', msg)
        self.assertIn('local win', msg)
        self.assertIn('Never invent Remotes.X', msg)

if __name__ == '__main__': unittest.main()
