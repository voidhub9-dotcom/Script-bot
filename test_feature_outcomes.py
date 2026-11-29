import json
import tempfile
import unittest
from feature_outcomes import (MARKER, parse_observation,save_before,compare_after,READ_ONLY_LUA)


def msg(place=123,job='job-a',stats=None,extra=None):
    obj={'place':place,'job':job,'stats':stats if stats is not None else [{'n':'Coins','t':'number','v':10}]}
    if extra:obj.update(extra)
    return MARKER+json.dumps(obj,separators=(',',':'))


class OutcomeTests(unittest.TestCase):
    def test_safe_read_only_code(self):
        for x in ('FireServer','InvokeServer','loadstring','HttpGet','SetAttribute'):
            self.assertNotIn(x,READ_ONLY_LUA)
    def test_parse(self):
        got=parse_observation(msg(),123)
        self.assertEqual(got['stats'][0]['v'],10)
        self.assertEqual(parse_observation(json.dumps(msg()),123)['job'],'job-a')
    def test_wrong_place(self):
        with self.assertRaises(ValueError):parse_observation(msg(),999)
    def test_wrong_type(self):
        with self.assertRaises(ValueError):
            parse_observation(msg(stats=[{'n':'Coins','t':'number','v':True}]),123)
    def test_truncated(self):
        with self.assertRaises(ValueError):parse_observation(msg()[:30],123)
    def test_observed_delta_is_not_proof(self):
        with tempfile.TemporaryDirectory() as d:
            sha='a'*64; before=parse_observation(msg(),123)
            save_before(d,20,123,sha,'feature_00001',before,now=100)
            after=parse_observation(msg(stats=[{'n':'Coins','t':'number','v':17}]),123)
            result=compare_after(d,20,123,sha,'feature_00001',after,now=120)
            self.assertEqual(result['status'],'observed_change')
            self.assertIn('No proof',result['interpretation'])
            with self.assertRaises(ValueError):
                compare_after(d,20,123,sha,'feature_00001',after,now=122)
    def test_no_change(self):
        with tempfile.TemporaryDirectory() as d:
            sha='a'*64; obs=parse_observation(msg(),123)
            save_before(d,20,123,sha,'feature_00001',obs,now=100)
            self.assertEqual(compare_after(d,20,123,sha,'feature_00001',obs,now=120)['status'],'no_observed_change')
    def test_job_mismatch_and_expiration(self):
        with tempfile.TemporaryDirectory() as d:
            sha='a'*64; obs=parse_observation(msg(),123)
            save_before(d,20,123,sha,'feature_00001',obs,now=100)
            with self.assertRaisesRegex(ValueError,'session changed'):
                compare_after(d,20,123,sha,'feature_00001',parse_observation(msg(job='job-b'),123),now=120)
            with self.assertRaisesRegex(ValueError,'expired'):
                compare_after(d,20,123,sha,'feature_00001',obs,now=500)
    def test_invalid_identity(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                save_before(d,20,123,'a'*64,'../bad',parse_observation(msg(),123))

if __name__=='__main__':unittest.main()
