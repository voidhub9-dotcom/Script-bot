from __future__ import annotations
import asyncio

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from config import Config
from instance_guard import InstanceAlreadyRunning, single_instance
from production_readiness import endpoint_issue, saved_state, probe_bridge, overall


class SingleInstanceTests(unittest.TestCase):
    def test_second_writer_refused_and_stale_lock_reusable(self):
        with tempfile.TemporaryDirectory() as root:
            with single_instance(root):
                with self.assertRaises(InstanceAlreadyRunning):
                    with single_instance(root):
                        self.fail('duplicate process got lock')
            # File persists, but flock is released.
            with single_instance(root):
                self.assertTrue((Path(root)/'.scriptbot-instance.lock').exists())

    def test_other_process_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with single_instance(root):
                script = ("import sys;from instance_guard import single_instance,InstanceAlreadyRunning;"
                          "\ntry:\n with single_instance(sys.argv[1]):pass\n"
                          "except InstanceAlreadyRunning:sys.exit(7)\n")
                p=subprocess.run([sys.executable,'-c',script,root],capture_output=True,
                                 text=True,timeout=6,cwd=str(Path(__file__).resolve().parents[1]))
                self.assertEqual(p.returncode,7,p.stderr)

    def test_lock_file_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root,'.scriptbot-instance.lock').symlink_to(Path(root,'target'))
            with self.assertRaises(OSError):
                with single_instance(root):pass


class ReadinessTests(unittest.TestCase):
    def test_remote_bridge_must_use_tls_auth(self):
        self.assertEqual(endpoint_issue('http://some-public-host.example/mcp','x'),
                         'non_tls_remote_bridge')
        self.assertEqual(endpoint_issue('https://some-public-host.example/mcp',''),
                         'remote_bridge_without_token')
        self.assertIsNone(endpoint_issue('http://127.0.0.1:16384/mcp',''))
        self.assertIsNone(endpoint_issue('https://some-public-host.example/mcp','secret'))
        self.assertIsNotNone(endpoint_issue('https://u:p@some-public-host.example/mcp','token'))

    def test_invalid_and_interrupted_state_block(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root,'session_supervisor.json')
            path.write_text('{oops')
            state=saved_state(root,target_place=123)
            self.assertTrue(state['manual_review_required'])
            self.assertEqual(overall(state, {'bridge_ready':True})['result'], 'BLOCKED_MANUAL_REVIEW')
            path.write_text(json.dumps({'schema':1,'status':'interrupted','active_operation':None}))
            self.assertTrue(saved_state(root)['manual_review_required'])
            path.write_text(json.dumps({'schema':1,'status':'healthy','active_operation':{'id':'x'}}))
            self.assertTrue(saved_state(root)['manual_review_required'])

    def test_does_not_change_saved_file(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root,'session_supervisor.json')
            body=json.dumps({'schema':1,'status':'healthy','active_operation':None})
            path.write_text(body)
            state=saved_state(root)
            self.assertEqual(path.read_text(),body)
            self.assertEqual(state['supervisor_status'],'healthy')


class BridgeProbeTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def make_factory(reply,tool=True):
        class Fake:
            def __init__(self,*args,**kwargs):
                self.call_tool=AsyncMock(return_value=reply)
            async def __aenter__(self):return self
            async def __aexit__(self,*args):pass
            async def list_tools(self):return ['get-data-by-code'] if tool else []
            def find_tool(self,*args):return 'get-data-by-code' if tool else None
            def arg_key(self,*args):return 'code' if tool else None
        return Fake

    async def test_good_identity_is_not_claimed_as_behavior_verified(self):
        cfg=Config(mcp_url='http://127.0.0.1:16384/mcp')
        report=await probe_bridge(cfg,target_place=123,target_universe=456,
                         client_factory=self.make_factory('SB_SESSION_ID:123:456:jobid12345'))
        self.assertTrue(report['bridge_ready'])
        self.assertEqual(report['identity'],'matched')
        self.assertNotIn('jobid12345',json.dumps(report))
        self.assertEqual(report['evidence'],'client_reported_only')

    async def test_sibling_same_universe_is_not_wrong_game(self):
        cfg=Config(mcp_url='http://127.0.0.1:16384/mcp')
        report=await probe_bridge(cfg,target_place=123,target_universe=456,
                         client_factory=self.make_factory('SB_SESSION_ID:789:456:jobid12345'))
        self.assertTrue(report['bridge_ready'])
        self.assertEqual(report['identity'],'same_universe_other_place')
        report=await probe_bridge(cfg,target_place=123,target_universe=0,
                         client_factory=self.make_factory('SB_SESSION_ID:789:456:jobid12345'))
        self.assertFalse(report['bridge_ready'])

    async def test_wrong_universe_blocks(self):
        cfg=Config(mcp_url='http://127.0.0.1:16384/mcp')
        report=await probe_bridge(cfg,target_place=123,target_universe=456,
                         client_factory=self.make_factory('SB_SESSION_ID:123:789:jobid12345'))
        self.assertFalse(report['bridge_ready'])
        self.assertEqual(report['identity'],'wrong_universe')

    async def test_missing_contract_never_calls_tool(self):
        cfg=Config(mcp_url='http://127.0.0.1:16384/mcp')
        factory=self.make_factory('SB_SESSION_ID:123:456:jobid12345',tool=False)
        report=await probe_bridge(cfg,client_factory=factory)
        self.assertEqual(report['inspection_contract'],'missing')
        self.assertFalse(report['bridge_ready'])

    async def test_bad_jobid_never_promoted(self):
        cfg=Config(mcp_url='http://127.0.0.1:16384/mcp')
        report=await probe_bridge(cfg,client_factory=self.make_factory('SB_SESSION_ID:123:456:'))
        self.assertFalse(report['bridge_ready'])
        self.assertEqual(report['identity'],'unavailable')

    async def test_block_remote_url_before_contact(self):
        cfg=Config(mcp_url='http://public.example/mcp',mcp_token='secret')
        def factory(*a,**kw):
            self.fail('must not connect to insecure URL')
        report=await probe_bridge(cfg,client_factory=factory)
        self.assertEqual(report['reason'],'non_tls_remote_bridge')

class SupervisorSafetyRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_heartbeat_misses_never_clear_interruption(self):
        from session_supervisor import SessionSupervisor, SessionUnavailable
        import hashlib
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root,threshold=2)
            good={'place_id':123,'universe_id':456,'job_id':'jobid12345'}
            op=s.begin(123,456,good,hashlib.sha256(b'print(1)').hexdigest())
            s.interrupt(op)
            for _ in range(4):
                s.observe_presence(123,456,present=False)
            self.assertEqual(s.snapshot()['status'],'interrupted')
            with self.assertRaises(SessionUnavailable):
                s.begin(123,456,good,hashlib.sha256(b'print(1)').hexdigest())

    async def test_begin_refused_during_recovery(self):
        from session_supervisor import SessionSupervisor, SessionUnavailable
        import hashlib
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root)
            started=asyncio.Event()
            release=asyncio.Event()
            async def hold_probe():
                started.set()
                await release.wait()
                return True
            task=asyncio.create_task(s.restore_connectivity(123,456,hold_probe,delay=0))
            await started.wait()
            self.assertEqual(s.snapshot()['status'],'recovering')
            with self.assertRaises(SessionUnavailable):
                s.begin(123,456,{'place_id':123,'universe_id':456,'job_id':'jobid12345'},
                        hashlib.sha256(b'print(1)').hexdigest())
            release.set()
            self.assertTrue(await task)

    async def test_cancel_during_backoff_never_leaves_recovering(self):
        from session_supervisor import SessionSupervisor
        with tempfile.TemporaryDirectory() as root:
            s=SessionSupervisor(root)
            first=asyncio.Event()
            async def not_ready():
                first.set()
                return False
            task=asyncio.create_task(s.restore_connectivity(123,456,not_ready,
                                                             max_attempts=2,delay=1.8))
            await first.wait()
            await asyncio.sleep(0.01)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(s.snapshot()['status'],'interrupted')
            restarted=SessionSupervisor(root)
            self.assertEqual(restarted.snapshot()['status'],'interrupted')

class RealMCPTransportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_http_handshake_calls_only_read_only_probe(self):
        from aiohttp import web
        calls=[]
        async def handler(request):
            request_data=await request.json()
            method=request_data.get('method')
            calls.append(method)
            if method=='notifications/initialized':
                return web.Response(status=202)
            if method=='initialize':
                payload={'protocolVersion':'2025-06-18', 'serverInfo':{'name':'offline-stub','version':'1.0'}}
            elif method=='tools/list':
                payload={'tools':[{'name':'get-data-by-code',
                                   'inputSchema':{'properties':{'code':{'type':'string'}}}}]}
            elif method=='tools/call':
                self.assertEqual(request_data['params']['name'],'get-data-by-code')
                submitted=request_data['params']['arguments']['code']
                self.assertIn('game.PlaceId',submitted)
                self.assertIn('game.JobId',submitted)
                self.assertNotIn('FireServer',submitted)
                payload={'content':[{'type':'text','text':'SB_SESSION_ID:123:456:jobid12345'}]}
            else:
                return web.Response(status=400)
            return web.json_response({'jsonrpc':'2.0','id':request_data['id'],'result':payload})
        app=web.Application()
        app.router.add_post('/mcp',handler)
        runner=web.AppRunner(app)
        await runner.setup()
        site=web.TCPSite(runner,'127.0.0.1',0)
        await site.start()
        port=site._server.sockets[0].getsockname()[1]
        try:
            result=await probe_bridge(Config(mcp_url=f'http://127.0.0.1:{port}/mcp'),
                                      target_place=123,target_universe=456,timeout=5)
            self.assertEqual(result['identity'],'matched')
            self.assertTrue(result['bridge_ready'])
            self.assertEqual(calls,['initialize','notifications/initialized','tools/list','tools/call'])
        finally:
            await runner.cleanup()


class AdditionalReadinessSafetyTests(unittest.TestCase):
    def test_corrupt_selected_game_does_not_crash(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root,'selected-game.json').write_text(json.dumps({'placeId':'garbled','universeId':'no'}))
            self.assertEqual(saved_state(root)['target_place_id'],0)

    def test_stale_supervisor_target_not_marked_ready(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root,'selected-game.json').write_text(json.dumps({'placeId':888,'universeId':456}))
            Path(root,'session_supervisor.json').write_text(json.dumps({
                'schema':1,'status':'healthy','active_operation':None,
                'target_place_id':123,'target_universe_id':456}))
            snapshot=saved_state(root)
            self.assertTrue(snapshot['selection_pending_revalidation'])
            self.assertEqual(overall(snapshot,{'bridge_ready':True})['result'],
                             'SELECTION_PENDING_REVALIDATION')
