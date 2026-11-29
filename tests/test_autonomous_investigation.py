import asyncio
import unittest
from autonomous_investigation import investigate, investigation_terms


def snapshot():
    return {'placeId': 123, 'jobId': 'job-1', 'records': [
        {'name': 'BidRequest', 'class': 'RemoteEvent', 'path': 'ReplicatedStorage.BidRequest'},
        {'name': 'HUD', 'class': 'ScreenGui', 'path': 'Players.LocalPlayer.PlayerGui.HUD'}]}


class InvestigationTests(unittest.TestCase):
    def test_terms_use_game_and_remote_names(self):
        terms = investigation_terms('Mog to Steal an Egg', snapshot())
        self.assertIn('mog', terms)
        self.assertIn('egg', terms)
        self.assertIn('bid', terms)

    def test_refuses_stale_inventory(self):
        async def run():
            return await investigate(None, 123, 'other-job', 'Egg Game', snapshot())
        original, report = asyncio.run(run())
        self.assertEqual(report['attempts'], 0)
        self.assertEqual(original, snapshot())

    def test_new_exact_paths_merged_and_not_claimed_verified(self):
        async def fake(mcp, place, query, timeout_seconds):
            return {'placeId': place, 'jobId':'job-1', 'records': [
                {'name':'EggPickup', 'class':'ProximityPrompt',
                 'path':'Workspace.EggPickup', 'evidence':'client-visible-object',
                 'behavior':'unverified'}], 'complete':True, 'reason':'complete',
                 'terms':('egg',)}
        updated, report = asyncio.run(investigate(None, 123, 'job-1',
                                                    'Mog to Steal an Egg', snapshot(), discover_fn=fake))
        self.assertEqual(report['newRecords'], 1)
        self.assertFalse(report['gameplayVerified'])
        self.assertIn('Workspace.EggPickup', [r['path'] for r in updated['records']])

    def test_adaptive_followup_discovers_additional_remote(self):
        searches = []
        async def fake(mcp, place, query, timeout_seconds):
            searches.append(query)
            if len(searches) == 1:
                records = [{'name': 'EggCollector', 'class': 'RemoteEvent',
                            'path': 'ReplicatedStorage.EggCollector'}]
            elif 'collector' in query:
                records = [{'name': 'CollectorReward', 'class': 'RemoteFunction',
                            'path': 'ReplicatedStorage.CollectorReward'}]
            else:
                records = []
            return {'placeId': place, 'jobId': 'job-1', 'records': records,
                    'reason': 'complete', 'complete': True, 'terms': ('egg',)}
        updated, report = asyncio.run(investigate(None, 123, 'job-1',
                        'Mog to Steal an Egg', snapshot(), discover_fn=fake))
        self.assertGreaterEqual(report['newRecords'], 2)
        self.assertTrue(any('collector' in q for q in searches[1:]))
        self.assertFalse(report['gameplayVerified'])
        self.assertTrue(updated['investigationDiscoveries'])
        self.assertLessEqual(len(searches), 4)

    def test_malformed_response_does_not_poison_inventory(self):
        async def fake(mcp, place, query, timeout_seconds):
            return {'placeId': place, 'jobId':'job-1', 'records': [
                    {'name':'A', 'class':'RemoteEvent', 'path': 'x' * 1000}]}
        original = snapshot()
        updated, report = asyncio.run(investigate(None, 123, 'job-1',
                                'Egg Game', original, discover_fn=fake))
        self.assertEqual(report['newRecords'], 0)
        self.assertEqual(updated['records'], original['records'])
        self.assertTrue(all(r['status']=='malformed' for r in report['searches']))

    def test_placeholder_title_uses_observed_interactable(self):
        state = {'placeId':123, 'jobId':'job-1', 'records': [
            {'name':'CollectEggsPrompt', 'class':'ProximityPrompt',
             'path':'Workspace.CollectEggsPrompt'}]}
        terms = investigation_terms('place 123', state)
        self.assertIn('collect', terms)
        self.assertIn('eggs', terms)

    def test_no_search_terms_never_guesses(self):
        updated, report = asyncio.run(investigate(None, 123, 'job-1',
                              'place 123', {'placeId':123,'jobId':'job-1','records': []}))
        self.assertEqual(report['status'], 'insufficient-evidence')
        self.assertFalse(report['gameplayVerified'])

    def test_wrong_session_not_merged(self):
        async def fake(mcp, place, query, timeout_seconds):
            return {'placeId': place, 'jobId':'stale-job', 'records':[
                {'name':'Fake', 'class':'RemoteEvent', 'path':'ReplicatedStorage.Fake'}]}
        updated, report = asyncio.run(investigate(None, 123, 'job-1',
                                                    'Mog to Steal an Egg', snapshot(), discover_fn=fake))
        self.assertEqual(report['newRecords'], 0)
        self.assertNotIn('ReplicatedStorage.Fake', [r['path'] for r in updated['records']])

    def test_timeout_does_not_fail_generation(self):
        async def fake(mcp, place, query, timeout_seconds):
            raise asyncio.TimeoutError()
        updated, report = asyncio.run(investigate(None, 123, 'job-1',
                                                    'Mog to Steal an Egg', snapshot(), discover_fn=fake))
        self.assertEqual(report['newRecords'], 0)
        self.assertEqual(report['status'], 'investigated')

if __name__ == '__main__': unittest.main()
