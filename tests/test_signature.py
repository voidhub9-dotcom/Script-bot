from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import _signature_issues  # noqa: E402

CTX_OBS = """### observed-remote-calls
{"remote":"BidRequest","method":"FireServer","args":["bid",100]}
{"remote":"EnterRequest","method":"FireServer","args":[]}
"""

CTX_SITES = """### remote-call-sites
remote=HiddenBidRequest script=Players.X.PlayerGui.HiddenBid.BidScreenScript
  local v_u_18 = v17:WaitForChild("HiddenBidRequest")
>   v_u_18:FireServer("Bid", v40)
  v_u_18:FireServer("Pass")
"""


class SignatureGateTests(unittest.TestCase):
    def test_count_mismatch_observed(self) -> None:
        script = (
            'local BidRequest = Tables:FindFirstChild("BidRequest") '
            "BidRequest:FireServer(amount)"
        )
        issues = _signature_issues(script, CTX_OBS)
        self.assertTrue(
            any("BidRequest" in i and "1 arg" in i for i in issues), issues
        )

    def test_matching_signature_passes(self) -> None:
        script = 'BidRequest:FireServer("bid", 100)'
        self.assertEqual(_signature_issues(script, CTX_OBS), [])

    def test_zero_arg_observed(self) -> None:
        script = 'EnterRequest:FireServer("hi")'
        issues = _signature_issues(script, CTX_OBS)
        self.assertTrue(any("EnterRequest" in i for i in issues), issues)

    def test_kind_mismatch(self) -> None:
        script = "BidRequest:FireServer(100, 50)"
        issues = _signature_issues(script, CTX_OBS)
        self.assertTrue(any("first argument" in i for i in issues), issues)

    def test_static_evidence_count(self) -> None:
        script = (
            'local H = Tables:WaitForChild("HiddenBidRequest") '
            "H:FireServer(1, 2, 3)"
        )
        issues = _signature_issues(script, CTX_SITES)
        self.assertTrue(any("HiddenBidRequest" in i for i in issues), issues)

    def test_static_match_passes(self) -> None:
        script = (
            'local H = Tables:WaitForChild("HiddenBidRequest") '
            'H:FireServer("Bid", 50)'
        )
        self.assertEqual(_signature_issues(script, CTX_SITES), [])

    def test_no_evidence_no_issues(self) -> None:
        script = "Anything:FireServer(1)"
        self.assertEqual(_signature_issues(script, "no remote evidence here"), [])

    def test_vararg_and_unpack_skipped(self) -> None:
        script = (
            "local f = function(...) BidRequest:FireServer(...) end "
            "local t = {1, 2} BidRequest:FireServer(unpack(t))"
        )
        self.assertEqual(_signature_issues(script, CTX_OBS), [])

    def test_method_mismatch(self) -> None:
        script = "BidRequest:InvokeServer('bid', 5)"
        issues = _signature_issues(script, CTX_OBS)
        self.assertTrue(any("InvokeServer" in i for i in issues), issues)


if __name__ == "__main__":
    unittest.main()
