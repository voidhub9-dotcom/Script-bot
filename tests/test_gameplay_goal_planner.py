import unittest
from dataclasses import replace
from feature_picker import discover_picker_choices, request_for_selection, selection_session_issue
from gameplay_goal_planner import plan_goals

class GameplayGoalsTests(unittest.TestCase):
    def test_description_gives_meaningful_destination_goals(self):
        snap={'placeId':555,'jobId':'live-job','records':[
            {'class':'RemoteFunction','name':'PickUpMachine','path':'ReplicatedStorage.FreeBelt.PickUpMachine'},
            {'class':'RemoteEvent','name':'PassPerks_SetSelling','path':'ReplicatedStorage.Remotes.PassPerks_SetSelling'},
        ]}
        choices=discover_picker_choices(snap,game_name='Sweep The Moon',game_description='Sweep dust, fill your canister, empty it for cash, upgrade tools and build conveyor belts')
        titles=[c.title for c in choices if c.proposed]
        self.assertIn('Auto Sweep', titles)
        self.assertIn('Auto Empty Canister', titles)
        self.assertIn('Auto Conveyor Management', titles)
        self.assertNotIn('Auto Open Screen', titles)
        self.assertTrue(all(c.place_id==555 and c.job_id=='live-job' for c in choices))
        request=request_for_selection([choices[0]])
        self.assertIn('"observed_place_id":555',request)
        self.assertIn('"observed_job_id":"live-job"',request)
        self.assertIn('hypothesis_only',request)
    def test_no_game_metadata_does_not_invent_goals(self):
        self.assertEqual(plan_goals({'records':[]},title='place 123',description=''), [])
    def test_client_object_paths_are_preserved_but_not_contracts(self):
        paths=['ReplicatedStorage.FreeBelt.PickUpMachine']
        goals=plan_goals({'records':[{'class':'RemoteFunction','path':paths[0],'name':'PickUpMachine'}]},description='Pick up machines for your factory')
        self.assertIn(paths[0],next(g.supporting_paths for g in goals if g.title=='Auto Conveyor Management'))
    def test_selection_identity_is_game_level_not_server_level(self):
        snap={'placeId':123,'jobId':'real-server','gameId':777,'records':[]}
        c=discover_picker_choices(snap,game_name='Steal Egg')[0]
        text=request_for_selection([c])
        self.assertIn('"observed_game_id":777',text)
        self.assertEqual(selection_session_issue(text,snap),'')
        # A queue or rejoin lands the client on a new server of the same game;
        # game.JobId changes, the game does not, so the evidence stays valid.
        self.assertEqual(selection_session_issue(
            text,{'placeId':123,'jobId':'other-server','gameId':777,'records':[]}),'')
        # The gameplay place of the same universe is still the same game.
        self.assertEqual(selection_session_issue(
            text,{'placeId':124,'jobId':'x','gameId':777,'records':[]}),'')
        # A different game, or no verifiable identity on either side, is rejected.
        self.assertIn('different Roblox',selection_session_issue(
            text,{'placeId':124,'jobId':'x','gameId':888,'records':[]}))
        self.assertIn('different Roblox',selection_session_issue(
            text,{'placeId':124,'jobId':'x','records':[]}))
        self.assertEqual(selection_session_issue('Auto Collect',snap),'')
    def test_mixed_sessions_rejected(self):
        c=discover_picker_choices({'placeId':1,'jobId':'a','records':[]},game_name='Steal Egg')[0]
        with self.assertRaises(ValueError):request_for_selection([c,replace(c,place_id=2,job_id='b')])
    def test_obvious_unrelated_ui_does_not_create_autoplay(self):
        choices=discover_picker_choices({'records':[{'name':'UI_Open_Screen','path':'ReplicatedStorage.Remotes.UI_Open_Screen','class':'RemoteEvent'}]},game_name='place 123')
        self.assertFalse(any(c.proposed for c in choices))

if __name__=='__main__':unittest.main()
