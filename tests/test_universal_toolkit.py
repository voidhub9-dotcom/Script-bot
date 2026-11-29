"""Universal toolkit: builder safety, project gates, pipeline wiring, and Lua behavior in a strict simulation.

The Lua scenarios run against tests/fixtures/roblox_sim.lua. A pass proves the toolkit's logic and cleanup
against that model of the Roblox API; it is NOT evidence that any feature works inside a real game.
"""
import hashlib
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config
from feature_audit import audit_script
from pipeline import Pipeline, _preflight_issues, _script_issues
from roblox import GameRef
import universal_toolkit as ut

try:
    from lupa import LuaRuntime
except ImportError:  # the simulation is optional where lupa is not installed
    LuaRuntime = None

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FakeLLM:
    last_provider = "fake"
    last_model_actual = "fake"

    def __init__(self):
        self.history = []

    async def chat(self, history, **kwargs):
        self.history.append(history)
        return "No code"


class BuilderTests(unittest.TestCase):
    def test_rejects_invalid_place_ids(self):
        for bad in (0, -1, "123", 1.5, None, True):
            with self.assertRaises(ValueError):
                ut.build_universal_toolkit(bad, "Game")

    def test_place_id_and_title_are_embedded_safely(self):
        title = 'Evil "title"\nos.exit() -- \\ ]] --[['
        script = ut.build_universal_toolkit(987654321, title)
        self.assertIn("local BUILT_FOR_PLACE = 987654321", script)
        self.assertNotIn("__PLACE__", script)
        self.assertNotIn("__GAME__", script)
        # the title stays on its own single line, so it cannot break out into code
        line = next(l for l in script.splitlines() if l.startswith("local GAME_NAME ="))
        literal = line.split("=", 1)[1].strip()
        if LuaRuntime is not None:
            # evaluate the literal in Lua: it must round-trip to exactly the title we passed in
            self.assertEqual(LuaRuntime().execute("return " + literal), title)
        else:
            self.assertNotIn("\n", literal)

    def test_title_is_truncated(self):
        script = ut.build_universal_toolkit(1, "x" * 500)
        line = next(l for l in script.splitlines() if l.startswith("local GAME_NAME ="))
        self.assertLessEqual(len(line), len("local GAME_NAME = ") + 102)

    def test_empty_title_falls_back(self):
        self.assertIn('local GAME_NAME = "Roblox"', ut.build_universal_toolkit(1, ""))

    def test_never_calls_a_remote_or_mutates_at_load(self):
        script = ut.build_universal_toolkit(1, "G")
        code = "\n".join(l for l in script.splitlines() if not l.strip().startswith("--"))
        self.assertNotRegex(code, r":\s*(?:FireServer|InvokeServer)\s*\(")
        self.assertNotRegex(code, r"\bReplicatedStorage\b")
        self.assertNotRegex(code, r"\bRemotes?\b")
        # every toggle starts off
        self.assertNotRegex(code, r"Toggle\(\{[^}]*Default\s*=\s*true")

    def test_size_stays_well_inside_pipeline_limits(self):
        self.assertLess(len(ut.build_universal_toolkit(1, "G").encode()), 60_000)

    def test_feature_manifest_tabs_exist_in_the_script(self):
        script = ut.build_universal_toolkit(1, "G")
        for tab in {t for t, _, _ in ut.FEATURES}:
            self.assertIn(f'Name = "{tab}"', script, tab)


class ProjectGateTests(unittest.TestCase):
    def setUp(self):
        self.script = ut.build_universal_toolkit(123, "Test Game")

    def test_structural_and_preflight_gates_pass(self):
        self.assertEqual(_script_issues(self.script), [])
        self.assertEqual(_preflight_issues(self.script), [])

    def test_feature_audit_has_no_blockers_or_warnings(self):
        audit = audit_script(self.script)
        self.assertEqual([(f.code, f.line) for f in audit.findings], [])
        self.assertEqual([f.title for f in audit.features if f.static_status in ("blocked", "review")], [])
        self.assertGreaterEqual(len(audit.features), 40)

    def test_every_action_control_has_a_callback(self):
        audit = audit_script(self.script)
        acting = [f for f in audit.features if f.control in ("Toggle", "Button", "Slider", "Dropdown", "Input")]
        self.assertGreaterEqual(len(acting), 40)
        self.assertEqual([f.title for f in acting if "no callback" in " ".join(f.details)], [])


class PipelineWiringTests(unittest.IsolatedAsyncioTestCase):
    async def _generate(self, config, verify=False, verify_result=None):
        llm = FakeLLM()
        pipe = Pipeline(config, llm)
        patches = [
            patch("roblox.resolve", new=AsyncMock(return_value=GameRef(place_id=4242, name="Some Game"))),
            patch.object(pipe, "_gather", new=AsyncMock(return_value=("context", "connected" if verify else ""))),
        ]
        if verify:
            patches += [patch.object(pipe, "_bridge_preflight", new=AsyncMock()),
                        patch.object(pipe, "_verify", new=AsyncMock(return_value=verify_result or (True, ["script loaded in live client"])))]
        for p in patches:
            p.start()
        try:
            result = await pipe.generate("Some Game", feature="general utility", verify=verify)
        finally:
            for p in patches:
                p.stop()
        return result, llm

    async def test_default_general_request_delivers_the_toolkit_without_a_model_call(self):
        result, llm = await self._generate(Config())
        self.assertEqual(llm.history, [])
        report = result.feature_audit["request_fulfillment"]
        self.assertEqual(report["delivery_mode"], "universal_toolkit")
        self.assertIn("Fly", result.script)
        self.assertIn("Player ESP", result.script)
        self.assertIn("Aim assist", result.script)
        self.assertIn("local BUILT_FOR_PLACE = 4242", result.script)
        self.assertEqual(len(report["universal_features"]), len(ut.FEATURES))
        self.assertEqual(result.provider, "local-deterministic")

    async def test_toolkit_never_claims_gameplay_was_fulfilled_or_verified(self):
        result, _ = await self._generate(Config())
        report = result.feature_audit["request_fulfillment"]
        self.assertFalse(report["gameplay_request_fulfilled"])
        self.assertFalse(report["gameplay_behavior_verified"])
        self.assertIn("none has been tested", report["limitation"])
        self.assertTrue(any("NOT written" in w for w in result.warnings))
        self.assertFalse(result.verified)

    async def test_script_hash_in_the_report_matches_the_delivered_script(self):
        result, _ = await self._generate(Config())
        self.assertEqual(result.feature_audit["script_sha256"], hashlib.sha256(result.script.encode()).hexdigest())

    async def test_live_startup_check_runs_with_the_toolkit_tag_and_must_pass(self):
        llm = FakeLLM()
        pipe = Pipeline(Config(), llm)
        verify = AsyncMock(return_value=(True, ["script loaded in live client"]))
        with patch("roblox.resolve", new=AsyncMock(return_value=GameRef(place_id=4242, name="G"))), \
             patch.object(pipe, "_gather", new=AsyncMock(return_value=("context", "connected"))), \
             patch.object(pipe, "_bridge_preflight", new=AsyncMock()), \
             patch.object(pipe, "_verify", new=verify):
            result = await pipe.generate("G", feature="general utility", verify=True)
        self.assertEqual(verify.call_args.kwargs.get("tag"), "SB_UNIVERSAL_TOOLKIT")
        self.assertTrue(result.verified)
        self.assertEqual(result.verification_level, "ui")

    async def test_failed_live_startup_blocks_delivery(self):
        from pipeline import VerificationFailed
        with self.assertRaises(VerificationFailed):
            await self._generate(Config(), verify=True, verify_result=(False, ["Snowy UI not loaded"]))

    async def test_flag_off_restores_the_old_read_only_hub(self):
        result, llm = await self._generate(Config(universal_toolkit=False))
        self.assertEqual(result.feature_audit["request_fulfillment"]["delivery_mode"], "read_only_fallback")
        self.assertNotIn("Fly", result.script)
        self.assertEqual(llm.history, [])

    async def test_fail_closed_flag_still_wins(self):
        from pipeline import VerificationFailed
        with self.assertRaises(VerificationFailed):
            await self._generate(Config(autonomous_general_fallback=False))

    async def _specific(self, config, verify=False, verify_results=None, gather_client=""):
        llm = FakeLLM()  # always answers "No code", so generation can never satisfy the gates
        pipe = Pipeline(config, llm)
        verify_mock = AsyncMock(side_effect=verify_results or [(True, ["script loaded in live client"])])
        with patch("roblox.resolve", new=AsyncMock(return_value=GameRef(place_id=4242, name="G"))), \
             patch.object(pipe, "_gather", new=AsyncMock(return_value=("context", gather_client))), \
             patch.object(pipe, "_bridge_preflight", new=AsyncMock()), \
             patch.object(pipe, "_verify", new=verify_mock):
            return await pipe.generate("G", feature="Auto Sweep", verify=verify, max_attempts=2), llm, verify_mock

    async def test_failed_specific_request_falls_back_and_says_so(self):
        result, llm, _ = await self._specific(Config())
        report = result.feature_audit["request_fulfillment"]
        self.assertEqual(report["delivery_mode"], "universal_toolkit")
        self.assertEqual(report["request_kind"], "specific")
        self.assertEqual(report["requested_feature"], "Auto Sweep")
        self.assertIs(report["requested_feature_built"], False)
        self.assertFalse(report["gameplay_request_fulfilled"])
        self.assertTrue(report["build_failure"])
        self.assertTrue(any("NOT built" in w for w in result.warnings))
        self.assertGreaterEqual(len(llm.history), 1)
        self.assertIn("Fly", result.script)

    async def test_fallback_toolkit_still_needs_the_live_startup_check(self):
        from pipeline import VerificationFailed
        with self.assertRaises(VerificationFailed) as ex:
            await self._specific(Config(), verify=True, gather_client="connected",
                                 verify_results=[(False, ["Snowy UI not loaded"])] * 6)
        self.assertTrue(any("Snowy UI not loaded" in line for line in ex.exception.log))

    async def test_infrastructure_failures_do_not_trigger_the_fallback(self):
        from pipeline import VerificationFailed
        with self.assertRaises(VerificationFailed):
            await self._specific(Config(), verify=True, gather_client="connected",
                                 verify_results=[(False, ["no executor connected"])] * 6)

    async def test_fallback_respects_both_flags(self):
        from pipeline import VerificationFailed
        for cfg in (Config(universal_toolkit=False), Config(autonomous_general_fallback=False)):
            with self.assertRaises(VerificationFailed):
                await self._specific(cfg)

    def test_config_reads_the_environment_flag(self):
        import os
        for raw, expected in (("0", False), ("false", False), ("1", True), ("", True)):
            with patch.dict(os.environ, {"UNIVERSAL_TOOLKIT": raw}):
                self.assertEqual(Config.from_env().universal_toolkit, expected, raw)


@unittest.skipIf(LuaRuntime is None, "lupa is not installed")
class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lua = LuaRuntime(unpack_returned_tuples=False)
        cls.sim = cls.lua.execute((FIXTURES / "roblox_sim.lua").read_text(encoding="utf-8"))
        cls.scenarios = cls.lua.execute((FIXTURES / "toolkit_scenarios.lua").read_text(encoding="utf-8"))

    def _run(self, source):
        result = self.scenarios(self.sim, source)
        failures = [result["failures"][i] for i in range(1, len(result["failures"]) + 1)]
        return int(result["checks"]), failures

    def test_every_scenario_passes(self):
        checks, failures = self._run(ut.build_universal_toolkit(123, "Test Game"))
        self.assertGreaterEqual(checks, 140)
        self.assertEqual(failures, [])

    def test_the_scenarios_can_actually_fail(self):
        base = ut.build_universal_toolkit(123, "Test Game")
        mutations = {
            "noclip never restores": ("if part.Parent then pcall(function() part.CanCollide = value end) end", "local _ = value"),
            "aim never unbinds": ("if f.bindName then pcall(function() RunService:UnbindFromRenderStep(f.bindName) end) end\n if f.circle then", "if f.circle then"),
            "esp keeps its folder": ("if espFolder then pcall(function() espFolder:Destroy() end) espFolder = nil end", "espFolder = nil"),
            "property typo": ("hum.WalkSpeed ~= opts.walkSpeed then hum.WalkSpeed = opts.walkSpeed", "hum.WalkSpeed ~= opts.walkSpeed then hum.WalkSped = opts.walkSpeed"),
            "unload skips features": ("for i = #features, 1, -1 do setFeature(features[i], false, true) end", "local _ = features"),
            "aim ignores the FOV radius": ("if dist <= opts.aimFov and (bestDist", "if (bestDist"),
            "hop may pick the current server": ("server.id ~= game.JobId", "server.id ~= nil"),
        }
        for name, (old, new) in mutations.items():
            self.assertIn(old, base, name)
            _, failures = self._run(base.replace(old, new, 1))
            self.assertTrue(failures, f"mutation went unnoticed: {name}")


if __name__ == "__main__":
    unittest.main()
