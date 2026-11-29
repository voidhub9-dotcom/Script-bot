import unittest
from feature_picker import discover_candidates, request_for_selection, choice_label, choice_description


class FeaturePickerTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {'records': [
            {'class':'RemoteEvent','path':'ReplicatedStorage.Events.CollectEgg','name':'CollectEgg'},
            {'class':'RemoteFunction','path':'ReplicatedStorage.Events.SellItem','name':'SellItem'},
            {'class':'Tool','path':'Players.LocalPlayer.Backpack.EggTool','name':'EggTool'},
            {'class':'Folder','path':'ReplicatedStorage.Events','name':'Events'},
            {'class':'RemoteEvent','path':'ReplicatedStorage.Events.CollectEgg','name':'CollectEgg'},
            {'class':'RemoteEvent','path':'ReplicatedStorage.Debug','name':'Debug'},
        ]}
    def test_selectable_types_and_dedup(self):
        result = discover_candidates(self.snapshot)
        self.assertEqual({r.path for r in result}, {
            'ReplicatedStorage.Events.CollectEgg',
            'ReplicatedStorage.Events.SellItem',
            'Players.LocalPlayer.Backpack.EggTool'})
        self.assertTrue(all('unverified' in r.evidence for r in result))
    def test_no_preset_fakes(self):
        self.assertEqual(discover_candidates({'records': []}), [])
        self.assertEqual(discover_candidates({'records': [{'name':'CollectEgg','class':'RemoteEvent'}]}), [])
    def test_bounded_and_untrusted(self):
        records = [{'name': 'Sell<script>' + str(i), 'path': 'P.' + str(i), 'class':'RemoteEvent'} for i in range(50)]
        result = discover_candidates({'records':records})
        self.assertEqual(len(result), 25)
        self.assertTrue(all('<' not in r.title for r in result))
    def test_request_explicit_not_claimed_verified(self):
        result = discover_candidates(self.snapshot)
        request = request_for_selection(result[:2])
        self.assertIn('investigate', request.lower())
        self.assertIn('do not invent remote calls', request.lower())
    def test_same_named_objects_have_distinct_labels_and_exact_paths(self):
        snapshot = {'records': [
            {'class':'RemoteFunction','path':'ReplicatedStorage.Pets.Purchase','name':'Purchase'},
            {'class':'RemoteFunction','path':'ReplicatedStorage.Shop.Purchase','name':'Purchase'},
            {'class':'RemoteFunction','path':'ReplicatedStorage.Pets.Special.Purchase','name':'Purchase'},
        ]}
        choices = discover_candidates(snapshot)
        labels = [choice_label(c, choices) for c in choices]
        self.assertEqual(len(set(labels)), 3)
        self.assertTrue(all(len(label) <= 100 for label in labels))
        self.assertTrue(all('behavior unknown' in choice_description(c) for c in choices))
        request = request_for_selection(choices[:2])
        self.assertIn(choices[0].path, request)
        self.assertIn(choices[1].path, request)
        self.assertIn('untrusted metadata', request)

    def test_colliding_parent_suffixes_are_disambiguated(self):
        snapshot = {'records': [
            {'class':'RemoteFunction','path':'ReplicatedStorage.A.Shop.Purchase','name':'Purchase'},
            {'class':'RemoteFunction','path':'ReplicatedStorage.B.Shop.Purchase','name':'Purchase'},
        ]}
        choices = discover_candidates(snapshot)
        self.assertNotEqual(choice_label(choices[0], choices), choice_label(choices[1], choices))

    def test_empty_is_not_generated(self):
        with self.assertRaises(ValueError):
            request_for_selection([])

if __name__ == '__main__':
    unittest.main()

class PotentialFeatureTests(unittest.TestCase):
    def test_title_suggests_gameplay_goal_without_fake_remote(self):
        from feature_picker import discover_picker_choices, request_for_selection
        choices = discover_picker_choices({'records': []}, game_name='Mog to Steal an Egg')
        self.assertEqual(len(choices), 1)
        self.assertEqual(choices[0].title, 'Auto Steal Egg')
        self.assertTrue(choices[0].proposed)
        self.assertFalse(choices[0].supporting_paths)
        request = request_for_selection(choices)
        self.assertIn('hypothesis_only', request)
        self.assertIn('Auto Steal Egg', request)
        self.assertNotIn('"path":"hypothesis:', request)

    def test_unfamiliar_game_constructs_new_goals(self):
        from feature_picker import discover_picker_choices
        choices = discover_picker_choices({'records': [
            {'class': 'ProximityPrompt', 'path': 'Workspace.SectorA.HarvestCrystal', 'name':'HarvestCrystal'},
            {'class': 'RemoteEvent', 'path': 'ReplicatedStorage.Machines.CraftGem', 'name':'CraftGem'},
        ]}, game_name='Unknown World')
        ideas = {c.title: c for c in choices if c.proposed}
        self.assertIn('Auto Harvest Crystal', ideas)
        self.assertIn('Auto Craft Gem', ideas)
        self.assertIn('Workspace.SectorA.HarvestCrystal', ideas['Auto Harvest Crystal'].supporting_paths)

    def test_raw_and_hypothesis_remain_separate(self):
        from feature_picker import discover_picker_choices, request_for_selection
        snap = {'records':[{'class':'RemoteFunction', 'path':'ReplicatedStorage.Shop.Purchase', 'name':'Purchase'}]}
        choices = discover_picker_choices(snap, game_name='Steal an Egg')
        kinds = {c.kind for c in choices}
        self.assertIn('PotentialFeature', kinds)
        self.assertIn('RemoteFunction', kinds)
        request = request_for_selection(choices[:2])
        self.assertIn('potential_feature_goal', request)
        self.assertIn('observed_object', request)

    def test_no_guess_from_numeric_place_or_generic_names(self):
        from feature_picker import discover_picker_choices
        self.assertEqual(discover_picker_choices({'records':[]}, game_name='place 77922212238973'), [])
        self.assertFalse(any(c.proposed for c in discover_picker_choices({'records':[{'name':'RequestData', 'path':'R.RequestData', 'class':'RemoteEvent'}]}, game_name='place 123')))

    def test_bounded_and_sanitized_untrusted_title(self):
        from feature_picker import discover_picker_choices, choice_label
        choices = discover_picker_choices({'records':[]}, game_name='Steal <script> Egg')
        # No possibility title can inject HTML, executable markup or remote contracts.
        self.assertTrue(all('<' not in choice_label(c, choices) for c in choices))
        self.assertTrue(all(len(choice_label(c, choices)) <= 100 for c in choices))
