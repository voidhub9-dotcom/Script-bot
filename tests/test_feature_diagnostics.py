"""Evidence-first feature diagnosis without executing gameplay actions."""
import tempfile
import unittest
from pathlib import Path

from feature_audit import audit_script
from feature_diagnostics import diagnose_feature, trial_repair_feedback
from feature_receipts import record_receipt, read_receipts
from feature_test_plans import evaluate_repeated_trials
from dynamic_outcomes import load_trials, record_phase

SCRIPT = '''local sec = {}
sec:Button({Text="Auto Collect Coins", Callback=function()
  print("a tracked action would run here")
end})
sec:Toggle({Text="Show Health", Callback=function(v)
  local player = game:GetService("Players").LocalPlayer
  print(player.Health, v)
end})
'''

SHA = 'a'*64

def obs(value, *, kind='number', name='Stat.Coins', job='server-a'):
    return {'place':42, 'job':job, 'stats':[{'n':name,'t':kind,'v':value}]}


def trial(root, sha, fid, values, *, start=0, kind='number', name='Stat.Coins'):
    output = None
    for phase, value, at in zip(('off_start', 'off_end', 'on_start', 'on_end'),
                                values, (start, start+10, start+11, start+21)):
        output = record_phase(root,7,42,sha,fid,phase,
                              obs(value,kind=kind,name=name),now=at)
    return output


class FeatureDiagnosticsTests(unittest.TestCase):
    def test_neutral_rate_does_not_become_a_success_claim(self):
        audit = audit_script(SCRIPT)
        with tempfile.TemporaryDirectory() as d:
            first = trial(d,audit.script_sha256,audit.features[0].feature_id,[100,110,120,130])
            second = trial(d,audit.script_sha256,audit.features[0].feature_id,[200,210,220,230],start=100)
            self.assertNotEqual(first['trial_id'],second['trial_id'])
            diagnosis = diagnose_feature(audit,1,d,7,42)
            self.assertEqual(diagnosis['status'], 'no_measurable_difference')
            self.assertFalse(diagnosis['behavior_verified'])
            feedback = trial_repair_feedback(audit,d,7,42)
            self.assertIn('Auto Collect Coins',feedback)
            self.assertIn('NOT proof of success/failure',feedback)
            self.assertNotIn('Show Health',feedback)

    def test_observed_difference_is_only_an_association(self):
        audit = audit_script(SCRIPT)
        fid = audit.features[0].feature_id
        with tempfile.TemporaryDirectory() as d:
            trial(d,audit.script_sha256,fid,[0,10,20,120])
            trial(d,audit.script_sha256,fid,[0,10,20,100],start=100)
            report = diagnose_feature(audit,1,d,7,42)
            self.assertEqual(report['status'], 'repeatable_association_only')
            self.assertFalse(report['behavior_verified'])
            self.assertEqual(trial_repair_feedback(audit,d,7,42),'')

    def test_exact_version_human_failure_is_prioritized(self):
        audit = audit_script(SCRIPT)
        with tempfile.TemporaryDirectory() as d:
            record_receipt(d,7,42,audit,1,'fail',note='Does not collect coins')
            receipts = read_receipts(d,7,42,audit)
            self.assertEqual(diagnose_feature(audit,1,d,7,42,receipts)['status'],
                             'human_reported_failure')
            changed = audit_script(SCRIPT+'\n-- newer version\n')
            current = read_receipts(d,7,42,changed)
            self.assertEqual(diagnose_feature(changed,1,d,7,42,current)['human_report'],
                             'unreported')

    def test_unrelated_stat_not_assigned_to_feature(self):
        audit = audit_script(SCRIPT)
        fid = audit.features[0].feature_id
        with tempfile.TemporaryDirectory() as d:
            trial(d,audit.script_sha256,fid,[0,1,2,3],name='Stat.Experience')
            trial(d,audit.script_sha256,fid,[2,3,4,5],name='Stat.Experience',start=100)
            diag = diagnose_feature(audit,1,d,7,42)
            self.assertEqual(diag['status'],'untested_or_inconclusive')
            self.assertFalse(diag['candidate_metrics'])
            self.assertEqual(trial_repair_feedback(audit,d,7,42),'')

    def test_duplicate_trial_id_cannot_fake_repeatability(self):
        audit = audit_script(SCRIPT)
        fid = audit.features[0].feature_id
        with tempfile.TemporaryDirectory() as d:
            record = trial(d,audit.script_sha256,fid,[0,10,20,120])
            result = evaluate_repeated_trials(
                {'script_sha256':audit.script_sha256, 'place_id':42,
                 'feature_id':fid, 'candidate_metrics':[{'name':'Stat.Coins','name_overlap':1}]},
                [record,dict(record)])
            self.assertEqual(result['status'],'inconclusive')
            self.assertEqual(result['trials'],1)

    def test_boolean_off_on_feature_is_represented(self):
        audit = audit_script(SCRIPT)
        fid = audit.features[1].feature_id
        with tempfile.TemporaryDirectory() as d:
            trial(d,audit.script_sha256,fid,[False,False,False,True],
                  kind='boolean',name='Attr.HealthShown')
            trial(d,audit.script_sha256,fid,[False,False,False,True],
                  kind='boolean',name='Attr.HealthShown',start=100)
            report = diagnose_feature(audit,2,d,7,42)
            self.assertEqual(report['status'],'repeatable_association_only')
            self.assertEqual(report['trial_summary']['metrics'][0]['classification'],
                             'consistent_on_only_boolean_transition')
            self.assertFalse(report['behavior_verified'])

if __name__=='__main__': unittest.main()
