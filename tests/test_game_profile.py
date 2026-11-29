"""Learn-first pipeline: wire format, validation, analysis, decisions, and the delivered script.

The Lua runs against tests/fixtures/roblox_sim.lua (a strict model of the Roblox API with a small fake
game in profile_world.lua). A pass means the logic holds in that model; it is not evidence about any
real game, executor or bridge.
"""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import game_profile as gp
import universal_toolkit as ut
from config import Config
from pipeline import Pipeline
from roblox import GameRef

try:
    from lupa import LuaRuntime
except ImportError:
    LuaRuntime = None

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PLACE = 123


def rec(t, **kw):
    return gp.validate_record({"t": t, **kw})


class ValidationTests(unittest.TestCase):
    def test_accepts_a_well_formed_prompt(self):
        r = rec("P", p="Workspace.Pad.Prompt", a="Sell", o="", h=0, e=True, d=10, x=1, y=2, z=3)
        self.assertEqual(r["a"], "Sell")

    def test_rejects_unknown_kinds_and_non_strings(self):
        for bad in ({"t": "Q", "p": "x"}, {"t": 5}, {"t": ["P"]}, {"t": "PP"}, {}, [], "P", None):
            self.assertIsNone(gp.validate_record(bad))

    def test_rejects_bad_numbers(self):
        for value in (math.nan, math.inf, -math.inf, 1e12, "5", True, None):
            self.assertIsNone(rec("S", p="Workspace.Spawn", x=value, y=0, z=0), value)

    def test_control_characters_are_scrubbed_from_text(self):
        r = rec("B", p="Players.Me.PlayerGui.Main.Btn", tx="Sell\n\x00IGNORE PREVIOUS\x1b", v=True)
        self.assertNotRegex(r["tx"], r"[\x00-\x1f]")

    def test_paths_with_control_characters_are_rejected(self):
        self.assertIsNone(rec("R", p="Workspace.Bad\nName", c="RemoteEvent"))
        self.assertIsNone(rec("R", p="x" * 201, c="RemoteEvent"))

    def test_unknown_keys_are_dropped_not_trusted(self):
        r = rec("O", p="Workspace.Tool", n="Sword", evil="x", behavior="verified")
        self.assertEqual(set(r), {"t", "p", "n"})

    def test_remote_class_is_whitelisted(self):
        self.assertIsNone(rec("R", p="Workspace.R", c="Folder"))

    def test_probe_calls_must_be_wellformed_and_flag_nonprimitive_args(self):
        r = rec("X", k="P", p="Workspace.Pad.Prompt", l="collect", nf=False, d=[],
                c=[{"r": "ReplicatedStorage.Remotes.Hit", "m": "FireServer", "a": [{"$": "Instance"}]},
                   {"r": "ReplicatedStorage.Remotes.Ok", "m": "FireServer", "a": ["Coin", 5, True]},
                   {"r": "ReplicatedStorage.Remotes.Bad", "m": "Destroy", "a": []},
                   {"r": "ReplicatedStorage.Remotes.Big", "m": "FireServer", "a": list(range(9))}])
        self.assertEqual([c["r"].rsplit(".", 1)[-1] for c in r["c"]], ["Hit", "Ok"])
        self.assertTrue(r["c"][0]["np"])
        self.assertFalse(r["c"][1]["np"])


class WireTests(unittest.TestCase):
    def page(self, items, page=0, total=None, scan="s1", place=PLACE, done=None):
        total = len(items) if total is None else total
        meta = {"placeId": place, "jobId": "j", "page": page, "count": len(items), "total": total,
                "done": (page * 6 + len(items) >= total) if done is None else done, "scanId": scan}
        values = [gp.MARKER + json.dumps(meta)] + [gp.ITEM_MARKER + json.dumps(i) for i in items]
        return "{" + ",".join(json.dumps(v) for v in values) + f",n={len(values)}" + "}"

    def good(self):
        return {"t": "R", "p": "ReplicatedStorage.R", "c": "RemoteEvent"}

    def test_valid_page_parses(self):
        self.assertEqual(len(gp.parse_page(self.page([self.good()]), PLACE, 0, "s1")["items"]), 1)

    def test_wrong_place_scan_or_page_is_rejected(self):
        self.assertIsNone(gp.parse_page(self.page([self.good()], place=999), PLACE, 0, "s1"))
        self.assertIsNone(gp.parse_page(self.page([self.good()], scan="other"), PLACE, 0, "s1"))
        self.assertIsNone(gp.parse_page(self.page([self.good()], page=1, total=7), PLACE, 0, "s1"))

    def test_one_malformed_record_poisons_the_page(self):
        self.assertIsNone(gp.parse_page(self.page([self.good(), {"t": "R", "p": "x", "c": "Folder"}]), PLACE, 0, "s1"))

    def test_count_and_done_flag_must_be_consistent(self):
        self.assertIsNone(gp.parse_page(self.page([self.good()], total=20), PLACE, 0, "s1"))  # claims done, is not
        self.assertIsNone(gp.parse_page(self.page([self.good()], total=1, done=False), PLACE, 0, "s1"))

    def test_status_requires_known_state_and_place(self):
        raw = gp.STATUS_MARKER + json.dumps({"state": "done", "total": 3, "placeId": PLACE})
        self.assertEqual(gp.parse_status(raw, PLACE, "s1")["total"], 3)
        self.assertIsNone(gp.parse_status(gp.STATUS_MARKER + json.dumps({"state": "weird", "total": 3, "placeId": PLACE}), PLACE, "s1"))
        self.assertIsNone(gp.parse_status(raw, 5, "s1"))
        self.assertIsNone(gp.parse_status("garbage", PLACE, "s1"))

    def test_scan_ids_are_validated_before_use_in_code(self):
        for bad in ("a'b", "x" * 40, "", "a b", "a\nb"):
            with self.assertRaises(ValueError):
                gp.start_code(bad, True)
        with self.assertRaises(ValueError):
            gp.page_code(-1, "ok")
        with self.assertRaises(ValueError):
            gp.page_code(gp.MAX_PAGES, "ok")


class AnalysisTests(unittest.TestCase):
    def prompt(self, name, action, enabled=True, x=0):
        return rec("P", p=f"Workspace.{name}.Prompt", a=action, o="", h=0, e=enabled, d=10, x=x, y=0, z=0)

    def test_first_matching_mechanic_wins(self):
        a = gp.analyze([self.prompt("Pad", "Sell Coins")], PLACE)
        self.assertEqual([m.id for m in a.mechanics], ["sell"])

    def test_monetized_and_disabled_targets_are_never_features(self):
        a = gp.analyze([self.prompt("Door", "VIP Gamepass"), self.prompt("Pad", "Collect", enabled=False)], PLACE)
        self.assertEqual(a.mechanics, [])
        self.assertEqual(a.monetized, 1)

    def test_nothing_learned_means_no_features(self):
        a = gp.analyze([rec("W", n="Map", c="Folder", k=40)], PLACE)
        plan = gp.decide(a)
        self.assertEqual(plan["features"], [])
        self.assertEqual(plan["learned"]["groups"], [])

    def test_hidden_buttons_are_ignored(self):
        a = gp.analyze([rec("B", p="Players.Me.PlayerGui.G.Btn", tx="Claim Reward", v=False)], PLACE)
        self.assertEqual(a.mechanics, [])

    def test_confidence_rises_with_evidence_and_observed_effects(self):
        one = gp.analyze([self.prompt("A", "Collect")], PLACE).mechanics[0].confidence
        many = gp.analyze([self.prompt(f"A{i}", "Collect") for i in range(5)], PLACE).mechanics[0].confidence
        effect = rec("X", k="P", p="Workspace.A.Prompt", l="collect", nf=False,
                     d=[{"p": "Players.Me.leaderstats.Cash", "o": "1", "n": "2"}], c=[])
        seen = gp.analyze([self.prompt("A", "Collect"), effect], PLACE).mechanics[0].confidence
        self.assertLess(one, many)
        self.assertLess(one, seen)
        self.assertLessEqual(max(many, seen), 0.95)

    def test_replays_exclude_nonprimitive_args_and_dedupe(self):
        call = {"r": "ReplicatedStorage.R.Hit", "m": "FireServer", "a": ["Coin", 5], "np": False}
        np_call = {"r": "ReplicatedStorage.R.Obj", "m": "FireServer", "a": [{"$": "Instance"}], "np": True}
        x1 = rec("X", k="P", p="Workspace.A.Prompt", l="collect", nf=False, d=[], c=[call, np_call])
        x2 = rec("X", k="P", p="Workspace.B.Prompt", l="collect", nf=False, d=[], c=[call])
        a = gp.analyze([x1, x2], PLACE)
        self.assertEqual(len(a.replays), 1)
        self.assertEqual(a.replays[0]["args"], ["Coin", 5])

    def test_enemies_are_grouped_by_name_without_numbers(self):
        a = gp.analyze([rec("N", p=f"Workspace.Zombie{i}", n=f"Zombie{i}", hp=50, m=50, x=0, y=0, z=0) for i in range(3)], PLACE)
        self.assertEqual(a.enemies[0]["name"], "Zombie")
        self.assertEqual(a.enemies[0]["count"], 3)

    def test_currencies_come_from_leaderstats_first(self):
        a = gp.analyze([rec("V", p="Players.Me.leaderstats.Cash", c="IntValue", v=5),
                        rec("V", p="ReplicatedStorage.Coins", c="IntValue", v=5)], PLACE)
        self.assertEqual(a.currencies, ["Cash"])

    def test_decisions_explain_themselves_and_flag_spending(self):
        a = gp.analyze([self.prompt("Pad", "Upgrade Speed")], PLACE)
        feature = gp.decide(a)["features"][0]
        self.assertTrue(feature["spends_currency"])
        self.assertTrue(feature["why"])


class DumpStorageTests(unittest.TestCase):
    def test_dump_is_written_atomically_and_verifiable(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = [rec("R", p="ReplicatedStorage.R", c="RemoteEvent")]
            analysis = gp.analyze(records, PLACE)
            path = gp.store_dump(tmp, PLACE, records, analysis, gp.decide(analysis), scan_id="s", job_id="j", complete=True)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["placeId"], PLACE)
            self.assertEqual(len(data["records"]), 1)
            self.assertEqual(len(data["sha256"]), 64)
            self.assertEqual([p.name for p in Path(tmp, "dumps").iterdir()], [f"{PLACE}.json"])


@unittest.skipIf(LuaRuntime is None, "lupa is not installed")
class SimulatedLearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lua = LuaRuntime(unpack_returned_tuples=False)
        cls.sim = cls.lua.execute((FIXTURES / "roblox_sim.lua").read_text(encoding="utf-8"))
        cls.build = cls.lua.execute((FIXTURES / "profile_world.lua").read_text(encoding="utf-8"))
        cls.learned_scenarios = cls.lua.execute((FIXTURES / "learned_scenarios.lua").read_text(encoding="utf-8"))

    @staticmethod
    def bridge(world, code):
        out = world.exec(code)
        items = [out[i] for i in range(1, len(out) + 1)]
        # the Delta mobile connector clips every returned string at 500 characters
        items = [v if not isinstance(v, str) or len(v) <= 500 else v[:500] + f"...(+{len(v) - 500} chars omitted)"
                 for v in items]
        if len(items) == 1:
            return items[0]
        return "{" + ",".join(json.dumps(v) for v in items) + f",n={len(items)}" + "}"

    def learn(self, active=True, prep=None):
        world = self.build(self.sim, "return")
        if prep:
            prep(world)
        sid = "scan0001"
        self.assertEqual(self.bridge(world, gp.start_code(sid, active)), f"SB_PROF_STARTED:{sid}")
        status = gp.parse_status(self.bridge(world, gp.status_code(sid)), PLACE, sid)
        records = []
        for page in range(gp.MAX_PAGES):
            meta = gp.parse_page(self.bridge(world, gp.page_code(page, sid)), PLACE, page, sid)
            self.assertIsNotNone(meta, f"page {page} failed validation")
            records += meta["items"]
            if meta["done"]:
                break
        return world, status, records

    def test_all_three_chunks_compile(self):
        compile_ = self.lua.eval("function(s) local f, e = load(s) if f then return 'OK' end return e end")
        for code in (gp.start_code("id1", True), gp.start_code("id1", False), gp.status_code("id1"), gp.page_code(0, "id1")):
            self.assertEqual(compile_(code), "OK")

    def test_full_dump_finds_the_game(self):
        world, status, records = self.learn()
        self.assertEqual(status["state"], "done")
        self.assertEqual(status["total"], len(records))
        counts = {}
        for r in records:
            counts[r["t"]] = counts.get(r["t"], 0) + 1
        self.assertEqual(counts["R"], 3)
        self.assertEqual(counts["P"], 5, "the two copies of the duplicated path are kept as ONE group record")
        self.assertEqual(status["mismatch"], 0)
        self.assertEqual(status["grouped"], 1)
        copies = [r for r in records if r["t"] == "P" and r["p"] == "Workspace.Dup.Coin.Prompt"]
        self.assertEqual([r.get("cp") for r in copies], [2])
        self.assertEqual(counts["B"], 2)
        self.assertEqual(counts["N"], 1)
        self.assertEqual(counts["O"], 1)
        self.assertGreaterEqual(counts["V"], 2)

    def test_probe_is_conservative(self):
        world, status, records = self.learn()
        self.assertIsNone(world.shopFired, "the shop prompt must never be fired")
        self.assertIsNone(world.vipFired, "the VIP prompt must never be fired")
        self.assertIsNone(world.upgraded, "spending buttons must never be pressed")
        root = world.me.Character.FindFirstChild(world.me.Character, "HumanoidRootPart")
        self.assertEqual((root.CFrame.Position.X, root.CFrame.Position.Z), (0, 0), "position must be restored")
        self.assertEqual(status["probe"]["targets"], 5)

    def test_observe_only_mode_fires_nothing(self):
        world, status, records = self.learn(active=False)
        self.assertEqual(len(world.fired), 0)
        self.assertIsNone(world.namecallHook)
        self.assertEqual([r for r in records if r["t"] == "X"], [])

    def test_probe_sees_effects_and_ignores_background_noise(self):
        world, status, records = self.learn()
        analysis = gp.analyze(records, PLACE, probe=status["probe"])
        remotes = {r["remote"].rsplit(".", 1)[-1] for r in analysis.replays}
        self.assertEqual(remotes, {"CollectCoin", "SellAll"})
        by_id = {m.id: m for m in analysis.mechanics}
        self.assertTrue(by_id["collect"].effects)
        self.assertEqual(analysis.monetized, 1)

    def test_decisions_come_only_from_what_was_learned(self):
        world, status, records = self.learn()
        plan = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))
        names = {f["feature"] for f in plan["features"]}
        self.assertIn("Auto sell", names)
        self.assertIn("Enemy ESP and auto attack", names)
        self.assertFalse(any("VIP" in n or "Robux" in n for n in names))

    def test_delivered_script_runs_the_learned_features(self):
        world, status, records = self.learn()
        plan = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))
        source = ut.build_universal_toolkit(PLACE, "Sim Game", plan["learned"])
        result = self.learned_scenarios(self.sim, self.build, source)
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["checks"], 30)

    def test_each_feature_says_whether_it_was_seen_working(self):
        world, status, records = self.learn()
        analysis = gp.analyze(records, PLACE, probe=status["probe"])
        verified = {m.id: m.verified for m in analysis.mechanics}
        self.assertTrue(verified["collect"] and verified["sell"] and verified["claim"], verified)
        self.assertFalse(verified["upgrade"], "the probe never fires spending targets, so it cannot have seen them work")
        plan = gp.decide(analysis)
        groups = {g["id"]: g for g in plan["learned"]["groups"]}
        self.assertTrue(groups["sell"]["verified"] and groups["sell"]["effect"])
        self.assertFalse(groups["upgrade"]["verified"])
        self.assertTrue(any("seen working during the probe" in line for line in plan["summary"]))

    def test_identical_copies_become_one_group_and_the_script_acts_on_every_copy(self):
        world, status, records = self.learn()
        self.assertEqual((status["mismatch"], status["grouped"]), (0, 1))
        probe = dict(status["probe"], mismatch=status["mismatch"], grouped=status["grouped"])  # what the pipeline passes on
        plan = gp.decide(gp.analyze(records, PLACE, probe=probe))
        groups = {g["id"]: g for g in plan["learned"]["groups"]}
        self.assertEqual(groups["collect"]["multi"], ["Workspace.Dup.Coin.Prompt"])
        source = ut.build_universal_toolkit(PLACE, "Sim Game", plan["learned"])
        self.assertIn("Workspace.Dup.Coin.Prompt", source)
        self.assertTrue(any("shared by several identical objects" in line for line in plan["summary"]))

    def test_round_trip_drops_a_path_that_resolves_to_another_object(self):
        # Two siblings named Gate; only the SECOND has a prompt. Its path is unique among recorded objects
        # (so the duplicate filter cannot see it) but FindFirstChild would return the first, prompt-less Gate.
        def prep(world):
            folder = world.makeInstance("Folder", "Mix", world.workspace)
            world.newPart("Gate", world.V3.new(40, 5, 40), folder)
            second = world.newPart("Gate", world.V3.new(41, 5, 41), folder)
            world.data(world.makeInstance("ProximityPrompt", "Prompt", second)).props.ActionText = "Open Gate"
        _, status, records = self.learn(prep=prep)
        self.assertFalse([r for r in records if "Mix.Gate" in (r.get("p") or "")], "the unaddressable prompt must not be recorded")
        self.assertEqual(status["mismatch"], 1, "only the prompt whose path resolves to another object; the duplicates are a group")

    def test_every_copy_in_a_group_is_acted_on_and_new_copies_are_picked_up(self):
        world, status, records = self.learn()
        learned = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))["learned"]
        source = ut.build_universal_toolkit(PLACE, "Sim Game", learned)
        result = self.learned_scenarios(self.sim, self.build, source, "copies")
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["checks"], 4)

    def test_destroyed_targets_are_not_fired_from_the_path_cache(self):
        world, status, records = self.learn()
        learned = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))["learned"]
        source = ut.build_universal_toolkit(PLACE, "Sim Game", learned)
        result = self.learned_scenarios(self.sim, self.build, source, "stale")
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["checks"], 4)

    def test_replays_stop_loudly_when_the_remote_vanishes(self):
        world, status, records = self.learn()
        learned = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))["learned"]
        source = ut.build_universal_toolkit(PLACE, "Sim Game", learned)
        result = self.learned_scenarios(self.sim, self.build, source, "vanish")
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["checks"], 4)

    def test_replays_refuse_a_remote_of_another_class(self):
        world, status, records = self.learn()
        learned = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))["learned"]
        source = ut.build_universal_toolkit(PLACE, "Sim Game", learned)
        result = self.learned_scenarios(self.sim, self.build, source, "class")
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["checks"], 4)

    def test_targets_missing_from_the_server_fail_loudly(self):
        world, status, records = self.learn()
        learned = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))["learned"]
        learned["groups"].append({"id": "collect", "label": "Ghost", "spends": False, "confidence": 0.5, "verified": False,
                                  "effect": "", "why": "", "prompts": ["Workspace.Nope.Prompt"], "clicks": [], "touches": [], "buttons": []})
        learned["replays"].append({"id": "r9", "label": "ghost", "mechanic": "collect", "remote": "ReplicatedStorage.Remotes.Nope",
                                   "method": "FireServer", "args": [], "evidence": "seen once"})
        source = ut.build_universal_toolkit(PLACE, "Sim Game", learned)
        result = self.learned_scenarios(self.sim, self.build, source, "ghost")
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        self.assertEqual(failures, [])
        self.assertGreaterEqual(result["checks"], 4)

    def test_learned_script_passes_the_project_gates(self):
        from feature_audit import audit_script
        from pipeline import _preflight_issues, _script_issues
        world, status, records = self.learn()
        plan = gp.decide(gp.analyze(records, PLACE, probe=status["probe"]))
        source = ut.build_universal_toolkit(PLACE, "Sim Game", plan["learned"])
        self.assertEqual(_script_issues(source), [])
        self.assertEqual(_preflight_issues(source), [])
        audit = audit_script(source)
        self.assertEqual([(f.code, f.line) for f in audit.findings], [])
        self.assertEqual([f.title for f in audit.features if f.static_status in ("blocked", "review")], [])
        self.assertLess(len(source.encode()), 120_000)

    def test_generic_script_carries_no_learned_code_or_remote_calls(self):
        generic = ut.build_universal_toolkit(PLACE, "G")
        for needle in ("FireServer", "InvokeServer", "resolvePath", "@@LEARNED"):
            self.assertNotIn(needle, generic)

    def test_hostile_names_cannot_break_out_of_the_script(self):
        hostile = 'x"]] end os.exit() --\n'
        records = [rec("P", p=f"Workspace.Pad.Prompt", a="Sell" + hostile, o="", h=0, e=True, d=10, x=0, y=0, z=0),
                   rec("S", p='Workspace.Sp"awn', n='Spa"\\wn', x=1, y=2, z=3)]
        plan = gp.decide(gp.analyze(records, PLACE))
        source = ut.build_universal_toolkit(PLACE, "G", plan["learned"])
        compile_ = self.lua.eval("function(s) local f, e = load(s) if f then return 'OK' end return e end")
        self.assertEqual(compile_(source), "OK")
        # the hostile text exists only inside a quoted string literal, never as code on its own line
        self.assertNotIn("\nos.exit()", source)
        self.assertNotIn("\n end os.exit()", source)


class FakeBridge:
    """Stands in for the MCP bridge: runs the bot's Lua inside the simulated world."""

    def __init__(self, world, bridge, corrupt_pages=False):
        self.world, self.bridge, self.corrupt = world, bridge, corrupt_pages
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def list_tools(self):
        return ["execute", "get-data-by-code"]

    def find_tool(self, *names):
        return next((n for n in names if n in ("execute", "get-data-by-code")), None)

    def arg_key(self, tool, *keys):
        return keys[0]

    async def call_tool(self, tool, args):
        code = next(iter(args.values()))
        self.calls.append(tool)
        out = self.bridge(self.world, code)
        if self.corrupt and "SB_PROF_PAGE" in str(out):
            return "garbage"
        return "ok" if tool == "execute" else out


class FakeLLM:
    last_provider = "fake"
    last_model_actual = "fake"

    def __init__(self):
        self.history = []

    async def chat(self, history, **kwargs):
        self.history.append(history)
        return "No code"


@unittest.skipIf(LuaRuntime is None, "lupa is not installed")
class PipelineLearningTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.lua = LuaRuntime(unpack_returned_tuples=False)
        cls.sim = cls.lua.execute((FIXTURES / "roblox_sim.lua").read_text(encoding="utf-8"))
        cls.build = cls.lua.execute((FIXTURES / "profile_world.lua").read_text(encoding="utf-8"))

    async def run_generate(self, feature="general utility", corrupt=False, **config):
        world = self.build(self.sim, "return")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pipe = Pipeline(Config(data_dir=tmp.name, **config), FakeLLM())
        pipe._LEARN_POLL_SECONDS = 0
        fake = FakeBridge(world, SimulatedLearningTests.bridge, corrupt_pages=corrupt)
        verify = AsyncMock(return_value=(True, ["script loaded in live client"]))
        with patch("roblox.resolve", new=AsyncMock(return_value=GameRef(place_id=PLACE, name="Sim Game"))), \
             patch.object(pipe, "_gather", new=AsyncMock(return_value=("context", "connected"))), \
             patch.object(pipe, "_bridge_preflight", new=AsyncMock()), \
             patch.object(pipe, "_select_client", new=AsyncMock(return_value=True)), \
             patch.object(pipe, "_probe_place", new=AsyncMock(return_value=True)), \
             patch.object(pipe, "_mcp", new=lambda: fake), \
             patch.object(pipe, "_verify", new=verify):
            result = await pipe.generate("Sim Game", feature=feature, verify=True, max_attempts=1)
        return result, verify, fake, tmp.name, pipe.llm

    async def test_general_request_learns_then_delivers_learned_features(self):
        result, verify, fake, data_dir, llm = await self.run_generate()
        report = result.feature_audit["request_fulfillment"]
        self.assertTrue(report["game_profile"]["learned"])
        self.assertTrue(report["game_profile"]["actionable"])
        self.assertIn("local LEARNED = {", result.script)
        self.assertNotIn("local LEARNED = nil", result.script)
        self.assertIn("Workspace.SellPad.Prompt", result.script)
        self.assertEqual(llm.history, [])
        self.assertIn("execute", fake.calls)
        self.assertTrue((Path(data_dir) / "dumps" / f"{PLACE}.json").is_file())
        self.assertIn("SB_UNIVERSAL_TOOLKIT", str(verify.call_args))
        self.assertFalse(report["gameplay_behavior_verified"])
        names = [f["feature"] for f in report["game_profile"]["features"]]
        self.assertIn("Auto sell", names)

    async def test_failed_dump_falls_back_to_the_generic_toolkit_and_says_so(self):
        result, _, _, _, _ = await self.run_generate(corrupt=True)
        report = result.feature_audit["request_fulfillment"]
        self.assertFalse(report["game_profile"]["learned"])
        self.assertIn("local LEARNED = nil", result.script)
        self.assertTrue(any("learning" in w for w in result.warnings))
        self.assertIn("Fly", result.script)

    async def test_flag_off_skips_learning_entirely(self):
        result, _, fake, data_dir, _ = await self.run_generate(game_profile=False)
        self.assertEqual(fake.calls, [])
        self.assertFalse(result.feature_audit["request_fulfillment"]["game_profile"]["learned"])
        self.assertFalse((Path(data_dir) / "dumps").exists())

    async def test_observe_only_flag_reaches_the_client_code(self):
        _, _, fake, _, _ = await self.run_generate(profile_active_probe=False)
        self.assertIn("execute", fake.calls)

    async def test_failed_specific_request_also_learns_first(self):
        result, _, fake, data_dir, _ = await self.run_generate(feature="Auto Sweep")
        report = result.feature_audit["request_fulfillment"]
        self.assertIs(report["requested_feature_built"], False)
        self.assertTrue(report["game_profile"]["learned"])
        self.assertIn("local LEARNED = {", result.script)


if __name__ == "__main__":
    unittest.main()
