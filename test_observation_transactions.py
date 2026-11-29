"""Production regressions for concurrent and corrupted observation trials."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import dynamic_outcomes as d

SHA = 'c'*64

def observation(value, job='s1'):
    return {'place': 42, 'job': job, 'stats': [{'n': 'Money', 't': 'number', 'v': value}]}

class TransactionTests(unittest.TestCase):
    def test_corrupt_prior_stat_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            d.record_phase(root,7,42,SHA,'control_001','off_start',observation(10),now=1)
            path = d._path(root,7,42,SHA,'control_001')
            doc = json.loads(path.read_text())
            doc['phases']['off_start']['observation']['stats'][0]['v'] = float('nan')
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, 'invalid numeric'):
                d.record_phase(root,7,42,SHA,'control_001','off_end',observation(12),now=11)

    def test_cross_server_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            d.record_phase(root,7,42,SHA,'control_001','off_start',observation(10),now=1)
            path = d._path(root,7,42,SHA,'control_001')
            doc = json.loads(path.read_text())
            doc['phases']['off_start']['observation']['job'] = 'another'
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, 'server identity'):
                d.record_phase(root,7,42,SHA,'control_001','off_end',observation(12),now=11)

    def test_corrupt_chronology_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            d.record_phase(root,7,42,SHA,'control_001','off_start',observation(10),now=1)
            d.record_phase(root,7,42,SHA,'control_001','off_end',observation(20),now=11)
            path = d._path(root,7,42,SHA,'control_001')
            doc = json.loads(path.read_text())
            doc['phases']['off_end']['time'] = 0
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, 'chronology'):
                d.record_phase(root,7,42,SHA,'control_001','on_start',observation(20),now=12)

    def test_simultaneous_phase_end_only_one_can_commit(self):
        with tempfile.TemporaryDirectory() as root:
            d.record_phase(root,7,42,SHA,'control_001','off_start',observation(10),now=1)
            gate = threading.Barrier(3)
            outcomes = []
            def worker():
                gate.wait()
                try:
                    result = d.record_phase(root,7,42,SHA,'control_001', 'off_end', observation(20), now=11)
                    outcomes.append(result['phase'])
                except ValueError:
                    outcomes.append('rejected')
            threads = [threading.Thread(target=worker) for _ in range(2)]
            for t in threads: t.start()
            gate.wait()
            for t in threads: t.join(timeout=5)
            self.assertFalse(any(t.is_alive() for t in threads))
            self.assertCountEqual(outcomes, ['off_end','rejected'])
            state = json.loads(d._path(root,7,42,SHA,'control_001').read_text())
            self.assertEqual(list(state['phases']), ['off_start','off_end'])

if __name__=='__main__': unittest.main()
