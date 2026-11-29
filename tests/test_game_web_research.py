import asyncio
import tempfile
import unittest
from unittest.mock import patch, AsyncMock
from game_web_research import _result, _relevance, research, research_goals
from feature_picker import Candidate, add_research_choices, request_for_selection


class ResearchTests(unittest.TestCase):
    def test_rejects_untrusted_urls_and_markup(self):
        self.assertIsNone(_result('script', 'http://evil.com/payload', '', 'x'))
        self.assertIsNone(_result('script', 'https://github.com.evil.com/abc', '', 'x'))
        item = _result('Auto <script> Steal Egg', 'https://github.com/user/repo', 'info', 'github')
        self.assertNotIn('<', item['title'])

    def test_relevance_not_generic(self):
        item = _result('Egg farm script', 'https://github.com/u/a', '', 'github')
        self.assertFalse(_relevance(item, 'Mog to Steal an Egg', 77922212238973))
        matched = _result('Mog to Steal an Egg auto steal', 'https://github.com/u/a', '', 'github')
        self.assertTrue(_relevance(matched, 'Mog to Steal an Egg', 77922212238973))

    def test_public_claims_do_not_create_contract(self):
        result = [{'title':'Mog to Steal an Egg auto steal egg', 'url':'https://github.com/u/a',
                   'summary':'auto steal egg', 'provider':'github'}]
        choices = add_research_choices([], result)
        self.assertTrue(choices and choices[0].proposed)
        self.assertFalse(choices[0].supporting_paths)
        req = request_for_selection(choices)
        self.assertIn('hypothesis_only', req)
        self.assertIn('https://github.com/u/a', req)
        self.assertNotIn('validated call contracts', req.split('NOT validated call contracts')[0])

    def test_cache(self):
        result = [{'title':'Mog to Steal an Egg auto steal egg', 'url':'https://github.com/u/a',
                   'summary':'', 'provider':'github', 'trust':'untrusted_public_claim'}]
        with tempfile.TemporaryDirectory() as d:
            with patch('game_web_research.search_public_sources', new_callable=AsyncMock) as mock:
                mock.return_value = result
                a = asyncio.run(research('Mog to Steal an Egg', 77922212238973, d))
                b = asyncio.run(research('Mog to Steal an Egg', 77922212238973, d))
            self.assertEqual(a, b)
            self.assertEqual(mock.call_count, 1)


if __name__ == '__main__':
    unittest.main()
