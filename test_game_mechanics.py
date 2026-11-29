import unittest
from game_mechanics import infer_goals
from feature_picker import discover_picker_choices, request_for_selection

class MechanicsTests(unittest.TestCase):
    def test_sweep_title_is_goal_not_verified_call(self):
        goals = infer_goals({'records': []}, 'Sweep The Moon')
        self.assertTrue(any('sweep moon' in g.title.lower() for g in goals))
        self.assertFalse(any(g.evidence_paths for g in goals))

    def test_generic_remote_container_is_not_a_feature(self):
        data={'records':[{'class':'RemoteEvent','name':'UI_Open_Screen','path':'ReplicatedStorage.Remotes.UI_Open_Screen'},
                         {'class':'RemoteEvent','name':'Lobby_Shop_Open','path':'ReplicatedStorage.Remotes.Lobby_Shop_Open'}]}
        goals=infer_goals(data,'Sweep The Moon')
        self.assertFalse(any('open remotes' in g.title.lower() or 'open screen' in g.title.lower() for g in goals))

    def test_interaction_beats_raw_remotes(self):
        data={'records':[{'class':'ProximityPrompt','name':'ClaimPrompt','path':'Workspace.Base.ClaimPrompt'},
                         {'class':'RemoteEvent','name':'Claim','path':'ReplicatedStorage.Remotes.Claim'}]}
        choices=discover_picker_choices(data,game_name='Some Game')
        self.assertTrue(choices[0].proposed)
        self.assertIn('claim',choices[0].title.lower())
        self.assertIn('Workspace.Base.ClaimPrompt',choices[0].supporting_paths)
        self.assertIn('hypothesis_only', request_for_selection([choices[0]]))

    def test_same_goal_groups_multiple_paths(self):
        data={'records':[{'class':'RemoteFunction','name':'ClaimReward','path':'ReplicatedStorage.A.ClaimReward'},
                         {'class':'RemoteFunction','name':'ClaimReward','path':'ReplicatedStorage.B.ClaimReward'}]}
        goals=infer_goals(data)
        target=next(g for g in goals if 'claim reward' in g.title.lower())
        self.assertEqual(len(target.evidence_paths),2)

    def test_limits_and_invalid_records(self):
        self.assertEqual(infer_goals(None),[])
        self.assertEqual(infer_goals({'records':'bad'}),[])
        self.assertEqual(len(infer_goals({'records':[None,{}, {'name':'Sell','path':'x','class':'RemoteFunction'}]},limit=0)),0)

if __name__=='__main__': unittest.main()
