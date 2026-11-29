"""Regression tests: General Utility must never deliver a settings-only shell."""
import sys
import os
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import Config
from pipeline import Pipeline, VerificationFailed, _script_issues
from production import ACTIVE_RUN
from roblox import GameRef
from request_fulfillment import (is_general_request, fulfillment_report, plan_features,
                                 module_implements_plan)
from snowy_shell import assemble, FeatureModule

EMPTY='''local url="https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local lib=loadstring(game:HttpGet(url))()
local win=lib:Window({Subtitle="Demo"})
local s=win:Tab({Name="UI Settings"}):Section({Title="Settings"})
s:Button({Text="Unload Script",Callback=function() win:Destroy() end})
getgenv().SnowyStudiosUnload=function() win:Destroy() end
'''
SNAP={'schema':2,'placeId':123,'jobId':'job','complete':True,
      'records':[{'path':'ReplicatedStorage.Events.ClaimReward','class':'RemoteEvent'}]}
OBS=[{'placeId':123,'jobId':'job','path':'ReplicatedStorage.Events.ClaimReward',
      'class':'RemoteEvent','method':'FireServer','argumentTypes':[]}]
MODULE='''return {run=function(ctx)
 local ReplicatedStorage = game:GetService("ReplicatedStorage")
 local remote = ReplicatedStorage:FindFirstChild("Events"):FindFirstChild("ClaimReward")
 if remote and remote:IsA("RemoteEvent") then remote:FireServer() end
end}'''

class FakeLLM:
    last_provider='fake'
    last_model_actual='fake'
    def __init__(self, replies): self.replies=list(replies);self.history=[]
    async def chat(self, history, **kwargs):
        self.history.append(history)
        return self.replies.pop(0) if self.replies else 'No code'

class FulfillmentTests(unittest.TestCase):
    def test_observation_window_default_and_limits(self):
        self.assertEqual(Config().passive_observation_seconds, 0)
        with patch.dict(os.environ, {"PASSIVE_OBSERVATION_SECONDS": "0"}):
            self.assertEqual(Config.from_env().passive_observation_seconds, 0)
        with patch.dict(os.environ, {"PASSIVE_OBSERVATION_SECONDS": "1000"}):
            self.assertEqual(Config.from_env().passive_observation_seconds, 60)

    def test_context_observes_before_spy_teardown(self):
        source = (Path(__file__).resolve().parents[1] / "pipeline.py").read_text()
        i = source.index('await asyncio.sleep(seconds)')
        j = source.index('observed = await self._read_spy(mcp)', i)
        self.assertLess(i, j)
        self.assertIn('is_general_request(feature)',source[i-900:i])

    def test_general_identification(self):
        for text in ('', 'general utility','_general utility_', 'quality of life'):
            self.assertTrue(is_general_request(text))
        self.assertFalse(is_general_request('Show a status'))

    def test_actual_27_line_shell_is_rejected(self):
        file=Path('/mnt/data/place-77922212238973_77922212238973_v6_460b8179e09f.lua')
        if file.exists():
            source=file.read_text()
            self.assertEqual(_script_issues(source), [])
            self.assertTrue(fulfillment_report(source, '_general utility_')['issues'])
        self.assertTrue(fulfillment_report(EMPTY,'general utility')['issues'])

    def test_specific_status_display_not_misclassified(self):
        self.assertFalse(fulfillment_report(EMPTY,'show a status')['issues'])
        self.assertTrue(fulfillment_report(EMPTY,'Auto Farm')['issues'])

    def test_plan_is_exact_current_session_observation_only(self):
        self.assertEqual(plan_features(SNAP,[]), [])
        self.assertEqual(len(plan_features(SNAP,OBS)),1)
        self.assertEqual(plan_features(SNAP,[{**OBS[0],'jobId':'stale'}]), [])
        p=plan_features(SNAP,OBS)[0]
        self.assertEqual(p.title, 'Claim Reward')
        self.assertTrue(module_implements_plan(MODULE,p))
        self.assertFalse(module_implements_plan('return {run=function(ctx) print("Done") end}',p))

    def test_deterministic_shell_audits_as_real_control(self):
        s=assemble(123,'Test',[FeatureModule('claim','Claim Reward',MODULE)])
        self.assertEqual(_script_issues(s),[])
        self.assertFalse(fulfillment_report(s,'general utility',plan_features(SNAP,OBS))['issues'])

class PipelineFulfillmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_default_does_not_deliver(self):
        llm=FakeLLM(['```lua\n'+EMPTY+'\n```'])
        pipe=Pipeline(Config(generate_attempts=1),llm)
        async def gather(*args, **kwargs):
            run=ACTIVE_RUN.get()
            run.inventory_snapshot=SNAP
            run.remote_observations.extend(OBS)
            return 'context',''
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=gather):
            result=await pipe.generate('Test',feature='general utility',verify=False)
        # The settings-only shell is still never delivered; the gate's reason is kept in the report
        # and the engine-level toolkit is delivered instead, labelled as not the request.
        self.assertNotIn('Snowy Studios Settings Only',result.script)
        self.assertNotEqual(result.script.strip(),EMPTY.strip())
        report=result.feature_audit['request_fulfillment']
        self.assertEqual(report['delivery_mode'],'universal_toolkit')
        self.assertFalse(report['requested_feature_built'])
        self.assertIn('request fulfillment',' '.join(report['build_failure']))
        self.assertEqual(len(llm.history), 1)
        # with the toolkit disabled the old behavior (raise) is unchanged
        pipe=Pipeline(Config(generate_attempts=1,universal_toolkit=False),FakeLLM(['```lua\n'+EMPTY+'\n```']))
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=gather):
            with self.assertRaises(VerificationFailed) as ex:
                await pipe.generate('Test',feature='general utility',verify=False)
        self.assertIn('request fulfillment',str(ex.exception.log))

    async def test_unattended_readonly_fallback_does_not_call_model(self):
        llm=FakeLLM([])
        pipe=Pipeline(Config(deterministic_snowy_shell=True,universal_toolkit=False),llm)
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=AsyncMock(return_value=('context',''))):
            result=await pipe.generate('Test',feature='general utility',verify=False)
        self.assertEqual(llm.history,[])
        self.assertIn('Player Stats',result.script)
        self.assertIn('Nearby Prompts',result.script)
        self.assertEqual(result.feature_audit['request_fulfillment']['delivery_mode'], 'read_only_fallback')
        self.assertFalse(result.feature_audit['request_fulfillment']['gameplay_request_fulfilled'])
        self.assertFalse(result.verified)

    async def test_unattended_fallback_can_fail_closed(self):
        llm=FakeLLM([])
        pipe=Pipeline(Config(autonomous_general_fallback=False),llm)
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=AsyncMock(return_value=('context',''))):
            with self.assertRaises(VerificationFailed):
                await pipe.generate('Test',feature='general utility',verify=False)
        self.assertEqual(llm.history,[])

    async def test_readonly_fallback_success_is_labeled_and_hash_bound(self):
        import hashlib
        llm=FakeLLM([])
        pipe=Pipeline(Config(),llm)
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=AsyncMock(return_value=('context','connected'))),\
             patch.object(pipe,'_bridge_preflight',new=AsyncMock()),\
             patch.object(pipe,'_verify',new=AsyncMock(return_value=(True,['script loaded in live client']))):
            result=await pipe.generate('Test',feature='general utility',verify=True)
        self.assertTrue(result.verified)
        self.assertEqual(result.provider,'local-deterministic')
        self.assertEqual(result.feature_audit['script_sha256'],hashlib.sha256(result.script.encode()).hexdigest())
        self.assertFalse(result.feature_audit['request_fulfillment']['gameplay_behavior_verified'])
        self.assertEqual(llm.history,[])

    async def test_fallback_requires_real_live_startup_pass(self):
        llm=FakeLLM([])
        pipe=Pipeline(Config(),llm)
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=AsyncMock(return_value=('context','connected'))),\
             patch.object(pipe,'_bridge_preflight',new=AsyncMock()),\
             patch.object(pipe,'_verify',new=AsyncMock(return_value=(False,['Snowy UI not loaded']))):
            with self.assertRaises(VerificationFailed):
                await pipe.generate('Test',feature='general utility',verify=True)
        self.assertEqual(llm.history,[])

    async def test_opt_in_shell_assembles_valid_module(self):
        llm=FakeLLM(['```lua\n'+MODULE+'\n```'])
        pipe=Pipeline(Config(deterministic_snowy_shell=True,generate_attempts=1),llm)
        async def gather(*args, **kwargs):
            run=ACTIVE_RUN.get()
            run.inventory_snapshot=SNAP
            run.remote_observations.extend(OBS)
            return 'context',''
        with patch('roblox.resolve',new=AsyncMock(return_value=GameRef(place_id=123,name='Test'))),\
             patch.object(pipe,'_gather',new=gather):
            result=await pipe.generate('Test',feature='general utility',verify=False)
        self.assertIn('SnowyStudiosUnload',result.script)
        self.assertIn('ClaimReward',result.script)
        self.assertFalse(result.feature_audit['request_fulfillment']['issues'])
        self.assertFalse(result.feature_audit['request_fulfillment']['gameplay_behavior_verified'])

if __name__=='__main__': unittest.main()
