"""Extra version-locked behavioral evidence and static diagnostics regressions."""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from feature_audit import audit_script, remote_call_modes, remote_class_conflicts
from feature_receipts import record_receipt, read_receipts, receipt_summary, failed_receipts_for_repair, feature_page
from pipeline import _script_issues

BASE = '''
local lib=loadstring(game:HttpGet("https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/main/SnowyUi"))()
local win
local function unload()
 if win and win.Destroy then win:Destroy() end
 getgenv().SnowyStudiosUnload=nil
end
getgenv().SnowyStudiosUnload=unload
win=lib:Window({Subtitle="Test"})
local tab=win:Tab({Name="UI Settings"})
local section=tab:Section({Title="Main",Column=1})
local frequency=5
section:Slider({Text="Frequency",Callback=function(v) frequency=v end})
section:Button({Text="Information",Callback=function() win:Notify({Text=tostring(frequency)}) end})
'''


class MoreFeatureTests(unittest.TestCase):
    def test_missing_callback_on_action_slider_blocks(self):
        script = BASE + 'section:Slider({Text="Ignored",Min=1,Max=10})\n'
        audit = audit_script(script)
        self.assertTrue(any(f.code == 'NO_CALLBACK' and f.severity == 'blocker'
                            for f in audit.findings))
        self.assertTrue(_script_issues(script))

    def test_slider_flag_only_warns_not_block(self):
        script = BASE + 'section:Slider({Text="Externally Read",Flag="exread"})\n'
        a = audit_script(script)
        self.assertFalse(a.blockers)
        self.assertTrue(any(f.code == 'NO_CALLBACK' and f.severity == 'warning'
                            for f in a.findings))

    def test_dead_slider_setting_rejected(self):
        script = BASE + '''
local multiplier=5
section:Slider({Text="Set multiplier",Callback=function(v) multiplier=v end})
'''
        self.assertTrue(any(f.code == 'DEAD_SETTING' for f in audit_script(script).findings))

    def test_used_slider_setting_allowed(self):
        a = audit_script(BASE)
        self.assertFalse(any(f.code == 'DEAD_SETTING' for f in a.findings))

    def test_flag_collision_warns(self):
        script = BASE + '''
section:Button({Text="A",Flag="duplicate",Callback=function() print(1) end})
section:Button({Text="B",Flag="duplicate",Callback=function() print(2) end})
'''
        a = audit_script(script)
        self.assertTrue(any(f.code == 'DUPLICATE_FLAG' for f in a.findings))
        self.assertFalse(a.blockers)

    def test_ids_survive_unrelated_line_insertions(self):
        before = audit_script(BASE)
        after = audit_script('-- additional comment\n' + BASE)
        self.assertEqual([f.feature_id for f in before.features],
                         [f.feature_id for f in after.features])

    def test_receipts_tied_to_sha_place_channel(self):
        a = audit_script(BASE)
        with tempfile.TemporaryDirectory() as tmp:
            record_receipt(tmp, 101, 202, a, 1, 'pass', actor_id=1234,
                           note='Slider updated expected UI value in a test session')
            saved = read_receipts(tmp, 101, 202, a)
            self.assertEqual(receipt_summary(a, saved)['pass'], 1)
            self.assertEqual(receipt_summary(a, read_receipts(tmp, 101, 203, a))['pass'], 0)
            self.assertEqual(receipt_summary(a, read_receipts(tmp, 102, 202, a))['pass'], 0)
            newer = audit_script(BASE + '\n-- new revision')
            self.assertEqual(receipt_summary(newer, read_receipts(tmp, 101, 202, newer))['pass'], 0)
            self.assertEqual(saved[a.features[0].feature_id]['method'], 'manual_user_report')

    def test_receipt_fail_and_revocation(self):
        a = audit_script(BASE)
        with tempfile.TemporaryDirectory() as tmp:
            record_receipt(tmp, 1, 2, a, 1, 'fail')
            self.assertEqual(receipt_summary(a, read_receipts(tmp, 1, 2, a))['fail'], 1)
            record_receipt(tmp, 1, 2, a, 1, 'untested')
            self.assertEqual(receipt_summary(a, read_receipts(tmp, 1, 2, a))['fail'], 0)
            self.assertEqual(receipt_summary(a, read_receipts(tmp, 1, 2, a))['untested'], 1)
            with self.assertRaises(ValueError):
                record_receipt(tmp, 1, 2, a, 1, '100%-PROVEN')
            with self.assertRaises(ValueError):
                record_receipt(tmp, 1, 2, a, 0, 'pass')
            with self.assertRaises(ValueError):
                record_receipt(tmp, 1, 2, a, 3, 'pass')
            with self.assertRaises(ValueError):
                record_receipt(tmp, 1, 2, a, 1, 'pass', note='x'*241)

    def test_failed_manual_feature_goes_to_fix_as_untrusted_data(self):
        a = audit_script(BASE)
        with tempfile.TemporaryDirectory() as tmp:
            record_receipt(tmp, 111, 222, a, 1, 'fail',
                           note='Changing frequency did not affect the action')
            reports = read_receipts(tmp, 111, 222, a)
            prompt = failed_receipts_for_repair(a, reports)
            self.assertIn('Changing frequency did not affect', prompt)
            self.assertIn('untrusted', prompt)
            self.assertNotIn('100% working', prompt)
            record_receipt(tmp, 111, 222, a, 1, 'pass')
            self.assertEqual(failed_receipts_for_repair(a,
                        read_receipts(tmp, 111, 222, a)), '')

    def test_concurrent_manual_results_are_not_lost(self):
        from concurrent.futures import ThreadPoolExecutor
        src = BASE + '\n'.join(
            f'section:Button({{Text="Feature{i}",Callback=function() print({i}) end}})'
            for i in range(16))
        a = audit_script(src)
        with tempfile.TemporaryDirectory() as tmp:
            with ThreadPoolExecutor(max_workers=8) as workers:
                list(workers.map(lambda i: record_receipt(tmp, 101, 202, a, i, 'pass'),
                                 range(1, 17)))
            self.assertEqual(receipt_summary(a, read_receipts(tmp, 101, 202, a))['pass'], 16)

    def test_name_only_remote_conflicts_not_claimed_as_proof(self):
        script = BASE + '''
local Remotes = {}
Remotes.Buy = game:GetService("ReplicatedStorage"):FindFirstChild("Buy")
local function tryAction() safeFire(Remotes.Buy) end
'''
        self.assertEqual(remote_call_modes(script)['Buy'], {'RemoteEvent'})
        conflicts = remote_class_conflicts(script, {'Buy': 'RemoteFunction'})
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(remote_class_conflicts(script, {'Buy': 'RemoteEvent'}), [])

    def test_bridge_observation_reports_class_conflict_not_success(self):
        from pipeline import Pipeline
        from config import Config
        class NoLLM: last_provider='none'
        class Bridge:
            def find_tool(self, *args): return args[0]
            def arg_key(self, tool, key): return 'code'
            async def call_tool(self, tool, args):
                return 'SB_READONLY_REMOTES:Buy:RemoteFunction'
        script = BASE + 'local Remotes={}\nRemotes.Buy=x\nlocal function f() safeFire(Remotes.Buy) end\n'
        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                pipe = Pipeline(Config(data_dir=tmp), llm=NoLLM())
                return await pipe._read_only_feature_observation(Bridge(), script)
        output = asyncio.run(run())
        self.assertIn('mismatch', output)
        self.assertIn('NOT proof', output)

    def test_pagination_includes_later_controls(self):
        src = BASE + '\n'.join(
            f'section:Button({{Text="Info{i}",Callback=function() print({i}) end}})'
            for i in range(30))
        a = audit_script(src)
        pages = []
        for page in range(1, 4):
            pg, count, rows = feature_page(a, {}, page, size=12)
            pages.extend(rows)
        self.assertEqual(len(pages), a.control_count)
        self.assertEqual(len({r['id'] for r in pages}), len(pages))
        self.assertEqual(pages[-1]['index'], a.control_count)
        with self.assertRaises(ValueError):
            feature_page(a, {}, 100)

    def test_v9_additional_dead_settings(self):
        sample = Path(__file__).resolve().parent / 'fixtures' / 'place-85834455114754_v9.lua'
        if not sample.exists(): self.skipTest('sample not present')
        a = audit_script(sample.read_text(encoding='utf-8'))
        dead = [f for f in a.findings if f.code == 'DEAD_SETTING']
        self.assertGreaterEqual(len(dead), 2)


if __name__ == '__main__':
    unittest.main()
