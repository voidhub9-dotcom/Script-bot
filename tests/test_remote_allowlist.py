import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote_allowlist import prompt_allowlist, evidence_blocked_repair

SNAP = {'placeId': 7, 'jobId': 'good', 'records': [
    {'path': 'ReplicatedStorage.Shop.Buy','class':'RemoteFunction'},
    {'path': 'ReplicatedStorage.Reward.Claim','class':'RemoteEvent'}]}
OBS = [{'placeId':7,'jobId':'good','path':'ReplicatedStorage.Reward.Claim',
        'class':'RemoteEvent','method':'FireServer','argumentTypes':['string']}]

class RemoteAllowlistTests(unittest.TestCase):
    def test_exact_call_shape_only(self):
        text=prompt_allowlist(SNAP,OBS)
        self.assertIn('ReplicatedStorage.Reward.Claim | FireServer | string',text)
        self.assertNotIn('ReplicatedStorage.Shop.Buy |',text)
    def test_missing_observations_never_invent(self):
        t=prompt_allowlist(SNAP,[])
        self.assertIn('NONE.',t)
        self.assertIn('Remotes.Offline',t)
    def test_stale_session_rejected(self):
        self.assertIn('NONE.',prompt_allowlist(SNAP,[{**OBS[0],'jobId':'old'}]))
    def test_no_contract_fail_fast(self):
        self.assertTrue(evidence_blocked_repair(['remote contract: remote:FireServer lacks exact-path observed argument evidence'],SNAP,[]))
        self.assertFalse(evidence_blocked_repair(['remote contract: remote:FireServer lacks exact-path observed argument evidence'],SNAP,OBS))
        self.assertFalse(evidence_blocked_repair(['feature audit L45: Remotes.Offline unassigned'],SNAP,[]))
    def test_nonremote_features_are_not_blocked(self):
        self.assertFalse(evidence_blocked_repair(['request fulfillment: no implemented gameplay utility'],SNAP,[]))

if __name__=='__main__': unittest.main()
