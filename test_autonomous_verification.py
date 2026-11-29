import unittest
from targeted_discovery import search_terms, scan_code, merge_evidence
from feature_test_plans import plan_for_feature,evaluate_repeated_trials

SHA='a'*64
class DirectedTests(unittest.TestCase):
 def test_untrusted_feature_words_never_execute(self):
  terms=search_terms('Auto Mog "); game:Shutdown() --')
  code=scan_code(0,'0123456789abcdef',terms)
  self.assertNotIn('game:Shutdown()',code)
  self.assertIn('mog',terms)
 def test_search_has_no_generic_game_words(self):
  self.assertEqual(search_terms('Make auto collect eggs for this game'),('collect','eggs'))
 def test_merge_session_safety(self):
  base={'jobId':'old','placeId':42,'records':[{'path':'ReplicatedStorage.Bid','class':'RemoteEvent'}]}
  directed={'jobId':'new','placeId':42,'terms':['bid'],'records':[{'path':'ReplicatedStorage.X','class':'RemoteEvent'}]}
  self.assertEqual(merge_evidence(base,directed),base)
 def test_targeted_evidence_priority(self):
  base={'jobId':'j','placeId':42,'complete':True,'records':[{'path':'Workspace.Widget','class':'Frame'}]}
  directed={'jobId':'j','placeId':42,'terms':('bid',),'complete':False,'records':[{'path':'ReplicatedStorage.Bid','class':'RemoteEvent'}]}
  new=merge_evidence(base,directed)
  self.assertFalse(new['complete'])
  self.assertEqual(new['records'][0]['path'],'ReplicatedStorage.Bid')
 def test_dynamic_plans_no_feature_whitelist(self):
  plan=plan_for_feature('control_001','Boost Acorn Harvest',SHA,
        [{'n':'Attr.Acorn','t':'number'},{'n':'Stat.Money','t':'number'}],place_id=42)
  self.assertEqual(plan['candidate_metrics'][0]['name'],'Attr.Acorn')
  self.assertFalse(plan['behavior_verified'])
 def test_background_rate_not_verified(self):
  p=plan_for_feature('control_001','Coins',SHA,[{'n':'Stat.Coins','t':'number'}],place_id=42)
  r={'script_sha256':SHA,'feature_id':'control_001','place_id':42,'job_id':'j',
     'metric_count':1,'metrics':[{'name':'Stat.Coins','kind':'numeric_rate','rate_difference_per_second':0.0}]}
  assessment=evaluate_repeated_trials(p,[r,r])
  self.assertFalse(assessment['behavior_verified'])
  self.assertEqual(assessment['metrics'][0]['mean_rate_difference'],0)
 def test_wrong_version_not_copied(self):
  p=plan_for_feature('control_001','Coins',SHA,[{'n':'Stat.Coins','t':'number'}],place_id=42)
  r={'script_sha256':'b'*64,'feature_id':'control_001','place_id':42,'job_id':'j',
     'metric_count':1,'metrics':[{'name':'Stat.Coins','kind':'numeric_rate','rate_difference_per_second':10}]}
  self.assertEqual(evaluate_repeated_trials(p,[r,r])['status'],'inconclusive')

if __name__=='__main__': unittest.main()

class TrialHistoryTests(unittest.TestCase):
 def test_history_is_version_bound_and_bounded(self):
  import tempfile
  from dynamic_outcomes import record_phase, load_trials
  with tempfile.TemporaryDirectory() as root:
   for k in range(12):
    for phase,value,t in zip(('off_start','off_end','on_start','on_end'),
          (100,110,120,130),(k*100,k*100+10,k*100+11,k*100+21)):
     record_phase(root,7,42,SHA,'control_001',phase,
       {'place':42,'job':'j','stats':[{'n':'Stat.Coins','t':'number','v':value}]},now=t)
   self.assertEqual(len(load_trials(root,7,42,SHA,'control_001',job_id='j')),10)
   self.assertEqual(load_trials(root,7,42,'c'*64,'control_001'),[])
   self.assertEqual(load_trials(root,7,42,SHA,'control_001',job_id='other'),[])

