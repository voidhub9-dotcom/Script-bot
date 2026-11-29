"""Tests for the auto-learner and feature-suggestion improvements."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feature_picker import (  # noqa: E402
    Candidate,
    _normalized_title,
    add_learned_choices,
    add_research_choices,
    learned_candidates,
)


class DecideSuggestionsTests(unittest.TestCase):
    def _decide(self, *mechanics):
        from game_profile import Analysis, Mechanic, decide
        mech_list = []
        for mid, label, prompts, confidence, verified, spends in mechanics:
            m = Mechanic(mid, label, spends)
            m.prompts.extend(prompts)
            m.confidence = confidence
            if verified:
                m.effects.append("observed working")
            mech_list.append(m)
        analysis = Analysis(place_id=1, counts={}, currencies=[], mechanics=mech_list,
                            locations=[], enemies=[], tools=[], remotes=0, monetized=0,
                            replays=[], probe={}, top_areas=[], complete=True,
                            remote_facts={}, windows=[], seats=0, bindables=0,
                            scan={}, memory={}, vocab_updates={})
        return decide(analysis)

    def test_decide_emits_ranked_suggestions(self) -> None:
        plan = self._decide(
            ("sell", "sell", ["ReplicatedStorage.Sell"], 0.9, False, True),
            ("collect", "collect", ["ReplicatedStorage.CollectA", "ReplicatedStorage.CollectB"], 0.7, False, False),
            ("open", "open", ["Workspace.Chest"], 0.8, True, False),
        )
        suggestions = plan.get("suggestions")
        self.assertIsInstance(suggestions, list)
        self.assertTrue(suggestions)
        titles = [s["feature"] for s in suggestions]
        # Non-spending features first; verified before unverified; then confidence.
        self.assertEqual(titles[0], "Auto open")
        self.assertEqual(titles[1], "Auto collect")
        self.assertEqual(titles[-1], "Auto sell")
        for s in suggestions:
            self.assertIn("confidence", s)
            self.assertIn("evidence", s)
            self.assertIsInstance(s["spends_currency"], bool)

    def test_suggestions_capped_at_eight(self) -> None:
        rows = [("m%d" % i, "thing%d" % i, ["P.%d" % i], 0.5, False, False) for i in range(12)]
        plan = self._decide(*rows)
        self.assertLessEqual(len(plan["suggestions"]), 8)


class NormalizedTitleTests(unittest.TestCase):
    def test_filler_and_punctuation_insensitive(self) -> None:
        self.assertEqual(_normalized_title("Auto Farm Eggs!"),
                         _normalized_title("auto   farm eggs"))
        self.assertEqual(_normalized_title("The Auto Sell All"),
                         _normalized_title("sell all"))


class ResearchDedupeTests(unittest.TestCase):
    def test_punctuation_duplicates_are_deduped(self) -> None:
        existing = [Candidate("Auto Farm Eggs", "goal:x", "PotentialFeature", "e", True)]
        results = [{"url": "https://example.com/a", "provider": "web",
                    "title": "Best script", "summary": "s",
                    "sourceIdeas": ["Auto Farm Eggs!"]}]
        out = add_research_choices(existing, results)
        titles = [c.title for c in out]
        self.assertEqual(len(titles), len(set(t.casefold() for t in titles)))
        self.assertEqual(sum("Farm Eggs" in t for t in titles), 1)

    def test_research_capped_at_four_additions(self) -> None:
        existing = []
        ideas = ["Idea %d" % i for i in range(9)]
        results = [{"url": "https://example.com/a", "provider": "web",
                    "title": "t", "summary": "s", "sourceIdeas": ideas[:5]},
                   {"url": "https://example.com/b", "provider": "web",
                    "title": "t", "summary": "s", "sourceIdeas": ideas[5:]}]
        out = add_research_choices(existing, results)
        added = [c for c in out if c.kind == "PublicResearch"]
        self.assertLessEqual(len(added), 4)


class LearnedCandidatesTests(unittest.TestCase):
    def _dump_dir(self, tmp: str, features) -> str:

        from game_profile import Analysis, Mechanic, store_dump
        mech = Mechanic("collect", "collect", False)
        mech.prompts.append("ReplicatedStorage.Collect")
        mech.confidence = 0.7
        analysis = Analysis(place_id=123, counts={}, currencies=[], mechanics=[mech],
                            locations=[], enemies=[], tools=[], remotes=0, monetized=0,
                            replays=[], probe={}, top_areas=[], complete=True,
                            remote_facts={}, windows=[], seats=0, bindables=0,
                            scan={}, memory={}, vocab_updates={})
        plan = {"features": features, "learned": {}, "summary": []}
        store_dump(tmp, 123, [], analysis, plan, scan_id="scan-x", job_id="job-x", complete=True)
        return tmp

    def test_learned_candidates_surface_and_rank(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self._dump_dir(tmp, [
                {"feature": "Auto sell", "mechanic": "sell", "confidence": 0.9,
                 "targets": 3, "spends_currency": True, "verified": False, "why": ["p"]},
                {"feature": "Auto collect", "mechanic": "collect", "confidence": 0.7,
                 "targets": 4, "spends_currency": False, "verified": False, "why": ["seen"]},
                {"feature": "Auto open", "mechanic": "open", "confidence": 0.8,
                 "targets": 2, "spends_currency": False, "verified": True, "why": ["worked"]},
            ])
            learned = learned_candidates(tmp, 123)
            titles = [c.title for c in learned]
            self.assertIn("Auto open", titles)
            self.assertIn("Auto collect", titles)
            self.assertNotIn("Auto sell", titles, "spending features are never surfaced")
            self.assertEqual(titles[0], "Auto open", "verified first, then confidence")
            self.assertTrue(all(c.proposed for c in learned))
            self.assertTrue(all("unverified" in c.evidence for c in learned))

    def test_no_dump_no_crash(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(learned_candidates(tmp, 999), [])

    def test_add_learned_choices_leads_and_dedupes(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self._dump_dir(tmp, [
                {"feature": "Auto collect", "mechanic": "collect", "confidence": 0.7,
                 "targets": 4, "spends_currency": False, "verified": False, "why": ["seen"]},
            ])
            learned = learned_candidates(tmp, 123)
            # A learned title already offered by the goal planner is a duplicate.
            duplicate_existing = [Candidate("Auto  Collect!!", "goal:y", "PotentialFeature", "e", True),
                                  Candidate("BuyEgg", "ReplicatedStorage.BuyEgg", "RemoteEvent", "e")]
            out = add_learned_choices(duplicate_existing, learned)
            self.assertEqual(len(out), 2)
            self.assertTrue(all(c.kind != "LearnedFeature" for c in out))
            # A learned title the planner missed leads the picker.
            fresh_existing = [Candidate("Goal Z", "goal:z", "PotentialFeature", "e", True),
                             Candidate("BuyEgg", "ReplicatedStorage.BuyEgg", "RemoteEvent", "e")]
            out2 = add_learned_choices(fresh_existing, learned)
            self.assertEqual(out2[0].kind, "LearnedFeature", "learned evidence leads the picker")
            self.assertEqual(out2[0].title, "Auto collect")


if __name__ == "__main__":
    unittest.main()
