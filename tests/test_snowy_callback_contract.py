"""Regression tests for Snowy callback errors seen in production."""
import unittest
from feature_audit import audit_script
from generation_guard import SNOWY_SCAFFOLD
from pipeline import _script_issues, _preflight_issues

BASE = SNOWY_SCAFFOLD.replace("PLACEID", "123") + "\n"

class CallbackContractTests(unittest.TestCase):
    def test_scaffold_is_not_rejected(self):
        self.assertEqual(_script_issues(BASE), [])
    def test_named_defined_callback_is_accepted(self):
        src = BASE + "\nlocal function bid(v) print(v) end\nsection:Toggle({Text='Bid', Callback=bid})"
        self.assertFalse(any(f.code == 'NO_CALLBACK' for f in audit_script(src).findings))
    def test_unbound_callback_is_rejected(self):
        src = BASE + "\nsection:Toggle({Text='Bid', Callback=unknownBid})"
        self.assertTrue(any(f.code == 'NO_CALLBACK' for f in audit_script(src).findings))
    def test_missing_callback_is_rejected(self):
        src = BASE + "\nsection:Toggle({Text='Bid', Default=false})"
        self.assertTrue(any(f.code == 'NO_CALLBACK' for f in audit_script(src).findings))
    def test_empty_callback_is_rejected(self):
        self.assertIn('empty UI callback found', _script_issues(BASE + "\nsection:Button({Text='Bad', Callback=function() end})"))
    def test_empty_callback_in_comment_not_rejected(self):
        self.assertNotIn('empty UI callback found', _script_issues(BASE + "\n-- Callback=function() end"))
    def test_wrong_snowy_method_is_rejected(self):
        self.assertTrue(any('Snowy Label' in x for x in _preflight_issues(BASE + "\nlocal lbl = section:Label('ok')\nlbl:Set('bad')")))

if __name__ == '__main__': unittest.main()
