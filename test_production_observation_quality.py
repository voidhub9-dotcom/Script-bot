"""Regressions against false positive OFF/ON test result labels."""
import unittest
from feature_test_plans import evaluate_repeated_trials

SHA = 'a' * 64
PLAN = {'script_sha256': SHA, 'place_id': 21, 'feature_id': 'control_001',
        'candidate_metrics': [{'name': 'Stat.Coins', 'name_overlap': 1}]}

def trial(delta, job='j', **extra):
    return {'script_sha256': SHA, 'place_id': 21, 'feature_id': 'control_001',
            'job_id': job, 'metric_count': 1, 'incomplete': False,
            'metrics': [{'name': 'Stat.Coins', 'kind': 'numeric_rate',
                         'rate_difference_per_second': delta}], **extra}

class RepeatabilityQualityTests(unittest.TestCase):
    def test_no_effect_is_not_consistent_success(self):
        summary = evaluate_repeated_trials(PLAN, [trial(0), trial(0)])
        self.assertEqual(summary['status'], 'observed_no_material_difference')
        self.assertFalse(summary['metrics'][0]['consistent_direction'])
        self.assertFalse(summary['behavior_verified'])

    def test_positive_direction_is_only_an_association(self):
        summary = evaluate_repeated_trials(PLAN, [trial(5), trial(4)])
        self.assertEqual(summary['status'], 'consistent_observed_difference')
        self.assertEqual(summary['metrics'][0]['classification'], 'consistent_positive_difference')
        self.assertFalse(summary['behavior_verified'])

    def test_mixed_trials_do_not_count_as_reliable(self):
        summary = evaluate_repeated_trials(PLAN, [trial(4), trial(-2)])
        self.assertEqual(summary['status'], 'mixed_observations')
        self.assertFalse(summary['metrics'][0]['consistent_direction'])

    def test_zero_mixed_with_positive_is_inconclusive(self):
        summary = evaluate_repeated_trials(PLAN, [trial(0), trial(4)])
        self.assertEqual(summary['status'], 'mixed_observations')

    def test_corrupt_histories_cannot_crash_report(self):
        summary = evaluate_repeated_trials(PLAN, [trial(1), {**trial(2), 'metrics': 'bad'}])
        self.assertEqual(summary['status'], 'inconclusive')
        self.assertEqual(summary['trials'], 1)

    def test_cross_server_comparisons_rejected(self):
        summary = evaluate_repeated_trials(PLAN, [trial(2), trial(3, job='other')])
        self.assertEqual(summary['status'], 'inconclusive')

    def test_unexpected_claim_not_used_as_evidence(self):
        summary = evaluate_repeated_trials(PLAN, [trial(2), trial(3, behavior_verified=True)])
        self.assertEqual(summary['status'], 'inconclusive')

    def test_nonfinite_delta_rejected(self):
        summary = evaluate_repeated_trials(PLAN, [trial(2), trial(float('nan'))])
        self.assertEqual(summary['status'], 'inconclusive')

if __name__ == '__main__':
    unittest.main()
