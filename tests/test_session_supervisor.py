"""Offline acceptance tests for restart, session identity and no-replay boundaries."""
from __future__ import annotations
import asyncio
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from config import Config
from pipeline import Pipeline
from roblox import GameRef
from session_supervisor import (SessionSupervisor, SessionUnavailable,
                                parse_fingerprint, same_session)
from gameplay_verification import evaluate_startup, evaluate_feature, script_sha256

GOOD = {'place_id':123, 'universe_id':456, 'job_id':'test-job-11'}
SHA = hashlib.sha256(b'print(1)').hexdigest()

class SupervisorTests(unittest.TestCase):
    def test_presence_is_weak_and_requires_consecutive_misses(self):
        with tempfile.TemporaryDirectory() as root:
            s = SessionSupervisor(root, threshold=3)
            s.observe_presence(123,456,present=True)
            self.assertEqual(s.snapshot()['status'],'unknown')
            s.observe_presence(123,456,present=False)
            s.observe_presence(123,456,present=False)
            self.assertEqual(s.snapshot()['status'],'unknown')
            s.observe_presence(123,456,present=False)
            self.assertEqual(s.snapshot()['status'],'degraded')
            s.observe_presence(123,456,present=True)
            self.assertEqual(s.snapshot()['status'],'degraded')
            self.assertEqual(s.snapshot()['heartbeat_misses'],0)

    def test_startup_is_version_and_server_bound(self):
        with tempfile.TemporaryDirectory() as root:
            s = SessionSupervisor(root)
            op = s.begin(123,456,GOOD,SHA)
            with self.assertRaises(SessionUnavailable): s.begin(123,456,GOOD,SHA)
            with self.assertRaises(SessionUnavailable): s.finish('fake', startup_passed=True,after=GOOD)
            done=s.finish(op,startup_passed=True,after=dict(GOOD))
            self.assertEqual(done['outcome'],'startup_verified')
            self.assertEqual(s.snapshot()['status'],'healthy')
            self.assertTrue(evaluate_startup(script='print(1)',start=GOOD,end=GOOD,
                        startup_passed=True,operation=done)['startup_verified'])
            self.assertFalse(evaluate_startup(script='print(2)',start=GOOD,end=GOOD,
                        startup_passed=True,operation=done)['startup_verified'])

    def test_server_teleport_mid_verification_blocks_next_execution(self):
        with tempfile.TemporaryDirectory() as root:
            s = SessionSupervisor(root)
            op=s.begin(123,456,GOOD,SHA)
            result=s.finish(op,startup_passed=True,after={**GOOD,'job_id':'different-job'})
            self.assertEqual(result['outcome'],'session_changed')
            self.assertEqual(s.snapshot()['status'],'interrupted')
            with self.assertRaises(SessionUnavailable): s.begin(123,456,GOOD,SHA)
            s.clear_quarantine(operator_approved=True)
            self.assertEqual(s.snapshot()['status'],'unknown')
            self.assertTrue(s.begin(123,456,GOOD,SHA))

    def test_universe_missing_on_heartbeat_cannot_clear_interrupted_state(self):
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root)
            op=s.begin(123,456,GOOD,SHA)
            s.interrupt(op)
            s.observe_presence(123,0,present=True)
            self.assertEqual(s.snapshot()['target_universe_id'],456)
            self.assertEqual(s.snapshot()['status'],'interrupted')
            with self.assertRaises(SessionUnavailable): s.begin(123,0,GOOD,SHA)
            with self.assertRaises(SessionUnavailable):
                s.observe_presence(123,789,present=True)
            self.assertEqual(s.snapshot()['status'],'interrupted')

    def test_cannot_bypass_interrupted_state_by_switching_games(self):
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root)
            op=s.begin(123,456,GOOD,SHA)
            s.interrupt(op)
            with self.assertRaises(SessionUnavailable):
                s.observe_presence(789,999,present=True)
            with self.assertRaises(SessionUnavailable):
                s.begin(789,999,{'place_id':789,'universe_id':999,'job_id':'new-job-55'},SHA)
            self.assertEqual(s.snapshot()['target_place_id'],123)
            self.assertEqual(s.snapshot()['status'],'interrupted')

    def test_restart_disarms_uncertain_execution(self):
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root)
            s.begin(123,456,GOOD,SHA)
            restarted=SessionSupervisor(root)
            self.assertEqual(restarted.snapshot()['status'],'interrupted')
            self.assertIsNone(restarted.snapshot()['active_operation'])
            with self.assertRaises(SessionUnavailable): restarted.begin(123,456,GOOD,SHA)
            with self.assertRaises(SessionUnavailable): restarted.clear_quarantine()

    def test_invalid_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root,'session_supervisor.json').write_text('{broken json')
            s=SessionSupervisor(root)
            self.assertEqual(s.snapshot()['status'],'quarantined')
            with self.assertRaises(SessionUnavailable): s.begin(123,456,GOOD,SHA)
            s.clear_quarantine(operator_approved=True)
            self.assertEqual(s.snapshot()['status'],'unknown')

    def test_fingerprint_requires_explicit_marker_and_job(self):
        self.assertIsNone(parse_fingerprint('123 456 test-job-11'))
        self.assertIsNone(parse_fingerprint('SB_SESSION_ID:123:456:'))
        self.assertEqual(parse_fingerprint('bridge\\nSB_SESSION_ID:123:456:test-job-11'),GOOD)
        self.assertFalse(same_session(GOOD,{**GOOD,'place_id':789}))
        self.assertFalse(same_session(GOOD,None))

    def test_human_report_not_automatically_accepted(self):
        report=evaluate_feature({'feature_id':'f','status':'human_reported_pass_unconfirmed',
                  'trial_summary':{'status':'consistent_observed_difference'}})
        self.assertEqual(report['level'],'user_reported_pass')
        self.assertFalse(report['behavior_verified'])

class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_recovery_uses_bounded_read_only_probes(self):
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root,now=lambda:1000.0)
            probe=AsyncMock(side_effect=[False,True])
            ok=await s.restore_connectivity(123,456,probe,max_attempts=2,delay=0)
            self.assertTrue(ok)
            self.assertEqual(probe.await_count,2)
            self.assertEqual(s.snapshot()['status'],'degraded')
            self.assertEqual(s.snapshot()['last_verified_at'],0)

    async def test_cooldown_and_quarantine_after_repeated_failures(self):
        clock=[1000.0]
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root,now=lambda:clock[0],threshold=2,cooldown_seconds=30)
            probe=AsyncMock(return_value=False)
            self.assertFalse(await s.restore_connectivity(123,456,probe,max_attempts=2,delay=0))
            self.assertEqual(probe.await_count,2)
            with self.assertRaises(SessionUnavailable):
                await s.restore_connectivity(123,456,probe,delay=0)
            clock[0]=1031.0
            self.assertFalse(await s.restore_connectivity(123,456,probe,max_attempts=1,delay=0))
            self.assertEqual(s.snapshot()['status'],'quarantined')
            clock[0]=5000
            with self.assertRaises(SessionUnavailable):
                await s.restore_connectivity(123,456,probe,delay=0)

    async def test_cancelled_recovery_is_not_healthy(self):
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root)
            async def cancelled():
                raise asyncio.CancelledError
            with self.assertRaises(asyncio.CancelledError):
                await s.restore_connectivity(123,456,cancelled,delay=0)
            self.assertEqual(s.snapshot()['status'],'interrupted')

    async def test_pipeline_good_startup_requires_matching_job(self):
        async def scenario(end_identity, expected_pass):
            with tempfile.TemporaryDirectory() as root:
                pipe=Pipeline(Config(data_dir=root),llm=object())
                pipe._STARTUP_SETTLE_SECONDS=0; pipe._SOAK_SECONDS=0
                mcp=AsyncMock();mcp.__aenter__.return_value=mcp
                mcp.find_tool=lambda *a:a[0];mcp.arg_key=lambda *a:'code'
                mcp.call_tool=AsyncMock(return_value='started')
                with patch.object(pipe,'_mcp',return_value=mcp), \
                     patch.object(pipe,'_select_client',AsyncMock(return_value=True)), \
                     patch.object(pipe,'_probe_place',AsyncMock(return_value=True)), \
                     patch.object(pipe,'_unload',AsyncMock()), \
                     patch.object(pipe,'_snowy_state',AsyncMock(side_effect=[False,True])), \
                     patch.object(pipe,'_console',AsyncMock(return_value=[])), \
                     patch.object(pipe,'_gui_names',AsyncMock(side_effect=[[],['NewSnowyUI']])), \
                     patch.object(pipe,'_read_only_feature_observation',AsyncMock(return_value='read-only')), \
                     patch.object(pipe,'_session_fingerprint',AsyncMock(side_effect=[GOOD,end_identity])):
                    ok,log=await pipe._verify('print(1)',GameRef(123,universe_id=456),[])
                self.assertEqual(ok,expected_pass)
                self.assertEqual(mcp.call_tool.await_count,1)
                snap=pipe.sessions.snapshot()
                self.assertEqual(snap['last_operation']['outcome'],
                                 'startup_verified' if expected_pass else 'session_changed')
                self.assertEqual(snap['status'], 'healthy' if expected_pass else 'interrupted')
                self.assertTrue(any('behavior NOT verified' in msg for msg in log) if expected_pass
                                else any('session identity changed' in msg for msg in log))
        await scenario(GOOD,True)
        await scenario({**GOOD,'job_id':'changed-job-22'},False)

    async def test_unknown_outcome_blocks_preflight_before_model(self):
        from pipeline import VerificationFailed
        with tempfile.TemporaryDirectory() as root:
            pipe=Pipeline(Config(data_dir=root),llm=object())
            pipe.sessions.begin(123,456,GOOD,SHA)
            restarted=Pipeline(Config(data_dir=root),llm=object())
            with patch.object(restarted,'_mcp') as access:
                with self.assertRaises(VerificationFailed) as cm:
                    await restarted._bridge_preflight(GameRef(123,universe_id=456),[])
                access.assert_not_called()
            self.assertIn('manual review', ' '.join(cm.exception.log))

    async def test_pipeline_refuses_to_execute_without_live_job(self):
        with tempfile.TemporaryDirectory() as root:
            pipe=Pipeline(Config(data_dir=root), llm=object())
            mcp=AsyncMock(); mcp.__aenter__.return_value=mcp
            mcp.find_tool=lambda *a:a[0];mcp.arg_key=lambda *a:'code'
            mcp.call_tool=AsyncMock(return_value='fake')
            with patch.object(pipe,'_mcp',return_value=mcp), \
                 patch.object(pipe,'_select_client',AsyncMock(return_value=True)), \
                 patch.object(pipe,'_probe_place',AsyncMock(return_value=True)), \
                 patch.object(pipe,'_unload',AsyncMock()), \
                 patch.object(pipe,'_snowy_state',AsyncMock(return_value=False)), \
                 patch.object(pipe,'_console',AsyncMock(return_value=[])), \
                 patch.object(pipe,'_gui_names',AsyncMock(return_value=[])):
                ok,log=await pipe._verify('print(1)',GameRef(123),[])
            self.assertFalse(ok)
            self.assertIn('JobId unavailable', '\\n'.join(log))
            # No call to any execute tool; only read-only identity query was sent.
            self.assertEqual(mcp.call_tool.await_count,1)
            self.assertNotEqual(pipe.sessions.snapshot()['status'],'healthy')

if __name__=='__main__': unittest.main()
