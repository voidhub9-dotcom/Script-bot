import tempfile
import unittest
from dynamic_outcomes import record_phase

SHA='b'*64

def obs(value, *,job='j1', place=42, name='Coins', truncated=False):
    return {'place':place,'job':job,'stats':[{'n':name,'t':'number','v':value}], 'truncated':truncated}

class DynamicOutcomeTests(unittest.TestCase):
    def run_phases(self, root, series, times=(0,10,11,21)):
        result=None
        for phase, value, at in zip(('off_start','off_end','on_start','on_end'),series,times):
            result=record_phase(root,7,42,SHA,'control_001',phase,obs(value),now=at)
        return result

    def test_background_income_not_false_positive(self):
        with tempfile.TemporaryDirectory() as root:
            result=self.run_phases(root,[100,1100,1200,2200])
            m=result['metrics'][0]
            self.assertEqual(m['off_rate_per_second'],100)
            self.assertEqual(m['on_rate_per_second'],100)
            self.assertEqual(m['rate_difference_per_second'],0)
            self.assertFalse(result['behavior_verified'])

    def test_increased_rate_observed_not_proven(self):
        with tempfile.TemporaryDirectory() as root:
            result=self.run_phases(root,[100,1100,1200,3200])
            self.assertEqual(result['metrics'][0]['rate_difference_per_second'],100)
            self.assertFalse(result['behavior_verified'])
            self.assertIn('not proof',result['interpretation'])

    def test_missing_metric_not_misreported(self):
        with tempfile.TemporaryDirectory() as root:
            record_phase(root,7,42,SHA,'control_001','off_start',obs(1),now=100)
            record_phase(root,7,42,SHA,'control_001','off_end',obs(2),now=110)
            record_phase(root,7,42,SHA,'control_001','on_start',obs(1,name='Points'),now=111)
            result=record_phase(root,7,42,SHA,'control_001','on_end',obs(2,name='Points'),now=121)
            self.assertEqual(result['metric_count'],0)
            self.assertEqual(result['status'],'inconclusive_no_comparable_metrics')

    def test_wrong_server_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            record_phase(root,7,42,SHA,'control_001','off_start',obs(1),now=100)
            with self.assertRaisesRegex(ValueError,'server changed'):
                record_phase(root,7,42,SHA,'control_001','off_end',obs(2,job='j2'),now=110)

    def test_out_of_order_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            record_phase(root,7,42,SHA,'control_001','off_start',obs(1),now=100)
            with self.assertRaisesRegex(ValueError,'out-of-order'):
                record_phase(root,7,42,SHA,'control_001','on_start',obs(1),now=111)

    def test_window_limits(self):
        with tempfile.TemporaryDirectory() as root:
            record_phase(root,7,42,SHA,'control_001','off_start',obs(1),now=100)
            with self.assertRaisesRegex(ValueError,'window'):
                record_phase(root,7,42,SHA,'control_001','off_end',obs(1),now=102)
            with self.assertRaisesRegex(ValueError,'window'):
                record_phase(root,7,42,SHA,'control_001','off_end',obs(1),now=500)

    def test_boolean_observation(self):
        def b(v): return {'place':42,'job':'j1','stats':[{'n':'Equipped','t':'boolean','v':v}]}
        with tempfile.TemporaryDirectory() as root:
            for phase,val,at in zip(('off_start','off_end','on_start','on_end'),(False,False,False,True),(10,20,21,31)):
                result=record_phase(root,7,42,SHA,'control_001',phase,b(val),now=at)
            self.assertEqual(result['metrics'][0]['kind'],'boolean_transition')
            self.assertFalse(result['behavior_verified'])

if __name__=='__main__': unittest.main()
