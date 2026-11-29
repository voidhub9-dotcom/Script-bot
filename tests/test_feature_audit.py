"""Read-only feature quality gate and evidence-report regressions."""
from __future__ import annotations

import json
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from feature_audit import audit_script, write_report, remote_names_for_observation, read_only_remote_probe_lua  # noqa: E402
from pipeline import _script_issues  # noqa: E402

BASE = '''
local lib = loadstring(game:HttpGet("https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"))()
local win
local function unload()
    if win and win.Destroy then win:Destroy() end
    getgenv().SnowyStudiosUnload = nil
end
getgenv().SnowyStudiosUnload = unload
win = lib:Window({Subtitle="Demo"})
local tab = win:Tab({Name="UI Settings"})
local sec = tab:Section({Title="Actions", Column=1})
sec:Button({Text="Show Info", Callback=function() win:Notify({Type="info", Title="Ok", Text="Ready"}) end})
sec:Input({Text="An Input", Placeholder="Enter placeholder text", Callback=function(v) print(v) end})
'''


class FeatureAuditTests(unittest.TestCase):
    def test_valid_structure_does_not_falsely_claim_behavior(self):
        audit = audit_script(BASE)
        self.assertEqual(audit.blockers, [])
        self.assertEqual(audit.control_count, 2)
        self.assertEqual(audit.as_dict(live_ui_passed=True)['feature_behavior_verified'], False)
        self.assertTrue(all(x.behavioral_status == 'not tested' for x in audit.features))
        self.assertEqual(_script_issues(BASE), [])

    def test_comments_and_literals_not_treated_as_executable(self):
        text = BASE + '''
-- Remotes.MissingThis
local example = "Remotes.DoesNotExist -- placeholder" 
--[[ :Button({Text="Not real", Callback=function() end}) ]]
'''
        audit = audit_script(text)
        self.assertEqual(audit.control_count, 2)
        self.assertEqual(audit.blockers, [])

    def test_defect_missing_remote_binding(self):
        script = BASE + '''
local Remotes = {}
Remotes.Foo = game:GetService("ReplicatedStorage"):FindFirstChild("Foo")
sec:Button({Text="Fail", Callback=function() if Remotes.Bar then print(Remotes.Bar) end end})
'''
        self.assertTrue(any(f.code == 'UNBOUND_REMOTE' for f in audit_script(script).findings))
        self.assertTrue(any('Remotes.Bar' in issue for issue in _script_issues(script)))

    def test_unload_later_local_is_rejected(self):
        script = BASE.replace('local win\n', '').replace('win = lib:Window', 'local win = lib:Window')
        self.assertTrue(any(x.code == 'LATE_WINDOW_SCOPE' for x in audit_script(script).findings))

    def test_no_callback_and_placeholder(self):
        script = BASE + 'sec:Button({Text="No callback", ButtonText="Go"})\n'
        self.assertTrue(any(x.code == 'NO_CALLBACK' for x in audit_script(script).findings))
        script = BASE + 'sec:Toggle({Text="Test", Callback=function() -- placeholder\nend})\n'
        self.assertTrue(any(x.code == 'PLACEHOLDER_CONTROL' for x in audit_script(script).findings))

    def test_auto_sell_must_actually_sell(self):
        script = BASE + '''
sec:Toggle({Text="Auto Sell Stuff", Callback=function(v)
    if v then safeFire(Remotes.RequestInventory) end
end})
'''
        self.assertTrue(any(x.code == 'AUTO_SELL_STUB' for x in audit_script(script).findings))
        # The helper call is evidence of an attempted sell, not proof that it
        # succeeded; behavioral_status remains untested.
        fixed = script.replace('RequestInventory', 'SellAll')
        a = audit_script(fixed)
        self.assertFalse(any(x.code == 'AUTO_SELL_STUB' for x in a.findings))
        self.assertEqual(a.features[-1].behavioral_status, 'not tested')

    def test_safe_invoke_contract(self):
        script = BASE + 'local function safeInvoke() return ok and res or nil, ok and nil or res end\nlocal ok, value = safeInvoke()'
        self.assertTrue(any(x.code == 'INVOKE_CONTRACT' for x in audit_script(script).findings))

    def test_actual_v9_known_issues(self):
        path = Path(__file__).resolve().parent / 'fixtures' / 'place-85834455114754_v9.lua'
        if not path.exists():
            self.skipTest('uploaded sample not present on deployed server')
        audit = audit_script(path.read_text(encoding='utf-8'))
        codes = {f.code for f in audit.findings}
        self.assertTrue({'LATE_WINDOW_SCOPE', 'UNBOUND_REMOTE', 'INVOKE_CONTRACT',
                         'AUTO_SELL_STUB', 'PLACEHOLDER_CONTROL'}.issubset(codes))
        self.assertGreater(audit.control_count, 30)
        self.assertIn('feature audit', '\n'.join(_script_issues(path.read_text(encoding='utf-8'))))

    def test_read_only_probe_never_calls_gameplay_remotes(self):
        src = BASE + '''
local Remotes = {}
Remotes.SellItem = game:GetService("ReplicatedStorage"):FindFirstChild("SellItem")
-- Remotes.Fake
local harmless = "Remotes.InsideString"
'''
        self.assertEqual(remote_names_for_observation(src), ['SellItem'])
        probe = read_only_remote_probe_lua(['SellItem'])
        self.assertIn('SB_READONLY_REMOTES:', probe)
        self.assertIn('GetDescendants', probe)
        self.assertNotIn('FireServer', probe)
        self.assertNotIn('InvokeServer', probe)
        self.assertNotIn('HttpGet', probe)
        self.assertNotIn('Destroy(', probe)
        self.assertNotIn('SetAsync', probe)

    def test_invoke_success_value_contract_valid_when_explicit_flag(self):
        src = BASE + '''
local function safeInvoke(r)
  local ok, result = pcall(function() return r:InvokeServer() end)
  return ok, result
end
local ok, result = safeInvoke(remote)
'''
        self.assertFalse(any(x.code == 'INVOKE_CONTRACT' for x in audit_script(src).findings))

    def test_live_read_only_observation_is_not_behavioral_proof(self):
        from config import Config
        from pipeline import Pipeline

        class NoNetworkLLM:
            last_provider = "none"

        class Stub:
            def find_tool(self, *names):
                return names[0]

            def arg_key(self, *args):
                return 'code'

            async def call_tool(self, tool, arguments):
                self.assert_no_actions = arguments['code']
                return 'SB_READONLY_REMOTES:SellAll:RemoteEvent,BuyItem:not-found'

        script = BASE + 'local Remotes={}\nRemotes.SellAll=x\nRemotes.BuyItem=y\n'
        async def check():
            with tempfile.TemporaryDirectory() as tmp:
                pipe = Pipeline(Config(data_dir=tmp), llm=NoNetworkLLM())
                bridge = Stub()
                message = await pipe._read_only_feature_observation(bridge, script)
                self.assertIn('1/2 names found', message)
                self.assertIn('NOT evidence', message)
                self.assertNotIn('FireServer', bridge.assert_no_actions)
                self.assertNotIn('InvokeServer', bridge.assert_no_actions)
                self.assertFalse(audit_script(script).as_dict()['feature_behavior_verified'])
        asyncio.run(check())

    def test_json_report_and_sha(self):
        audit = audit_script(BASE)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'deep' / 'audit.json'
            write_report(str(path), audit, place_id=101, live_ui_passed=True)
            payload = json.loads(path.read_text())
            self.assertEqual(payload['place_id'], 101)
            self.assertEqual(payload['script_sha256'], audit.script_sha256)
            self.assertEqual(payload['control_count'], 2)
            self.assertIs(payload['feature_behavior_verified'], False)


if __name__ == '__main__':
    unittest.main()
