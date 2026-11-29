"""Deterministic regressions for the independent review; no live services."""
import asyncio
import hashlib
import json
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from lupa import LuaRuntime

from config import Config
from game_intelligence import (MARKER, ITEM_MARKER, client_values, scan_code,
    parse_page, store_snapshot, load_snapshot, remote_evidence_issues)
from feature_contracts import (build_contracts, resolve_object_bindings,
    remote_contract_issues, observed_schemas)
from feature_audit import audit_script
from game_switch import wait_for_switch, SwitchSuperseded, SwitchTimeout
from llm import LLMClient, ChainedLLM, LLMError
from mcp_client import MCPClient, MCPError, _SessionGone
from pipeline import Pipeline
from production import ACTIVE_RUN, RunContext, tracked
from roblox import GameRef
from store import Store, new_session


def run(coro): return asyncio.run(coro)


def wrapped(values):
    return '{'+','.join(json.dumps(v) for v in values)+',n='+str(len(values))+'}'


def signed_rewrite(path, edit):
    obj=json.loads(path.read_text()); edit(obj)
    obj.pop('sha256',None)
    obj['sha256']=hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2).encode()).hexdigest()
    path.write_text(json.dumps(obj))


@pytest.mark.parametrize('value',[[],None,'text',3])
def test_snapshot_nonobject_fails_closed(tmp_path,value):
    p=tmp_path/'intelligence'/'123.json';p.parent.mkdir();p.write_text(json.dumps(value))
    assert load_snapshot(str(tmp_path),123) is None


@pytest.mark.parametrize('edit',[
    lambda d:d.update(capturedAt=float('nan')),
    lambda d:d.update(capturedAt=time.time()+300),
    lambda d:d.update(records=[None],count=1),
    lambda d:d.update(complete='true'),
    lambda d:d.update(count=99),
    lambda d:d.update(schema=1),
])
def test_snapshot_signed_invalid_payload_fails_closed(tmp_path,edit):
    p=store_snapshot(str(tmp_path),123,[],True)
    signed_rewrite(p,edit)
    assert load_snapshot(str(tmp_path),123) is None


def test_exact_json_escapes_survive_connector():
    record={'class':'RemoteEvent','name':'a"b\\n','path':'ReplicatedStorage.a"b\\n'}
    payload={'placeId':123,'page':0,'items':[record],'complete':True}
    raw=wrapped([MARKER+json.dumps(payload)])
    assert parse_page(raw,123,0)['items']==[record]
    assert client_values('{"a",n=2}')==[]
    assert client_values('{"truncated')==[]


def test_name_collision_is_not_a_class_conflict():
    snap={'complete':True,'records':[{'path':'Workspace.Bid','class':'Tool','name':'Bid'}]}
    source='Remotes.Bid = game:GetService("ReplicatedStorage"):FindFirstChild("Bid")'
    assert remote_evidence_issues(source,snap)==[]
    actual=source.replace('ReplicatedStorage','Workspace')
    assert remote_evidence_issues(actual,snap)
    snap['complete']=False
    assert remote_evidence_issues(actual,snap)  # exact positive evidence survives a partial scan


class LuaGame:
    """Execute the real inventory Lua against a tiny hierarchy/API simulator."""
    def __init__(self):
        self.lua=LuaRuntime(unpack_returned_tuples=True)
        def to_py(value):
            if not hasattr(value,'items'): return value
            keys=list(value.keys())
            if keys and all(isinstance(k,int) for k in keys):
                return [to_py(value[i]) for i in range(1,len(keys)+1)]
            return {k:to_py(v) for k,v in value.items()}
        self.lua.globals().json_encode=lambda v:json.dumps(to_py(v),ensure_ascii=False,separators=(',',':'))
        self.lua.execute('''
        unpack=table.unpack
        local env={}
        function getgenv() return env end
        function node(name,kind,path)
          local obj={Name=name,ClassName=kind,path=path,children={}}
          function obj:GetFullName() return self.path end
          function obj:GetChildren() return self.children end
          function obj:FindFirstChild(name)
            for _,v in ipairs(self.children) do if v.Name==name then return v end end
          end
          function obj:FindFirstChildOfClass(kind)
            for _,v in ipairs(self.children) do if v.ClassName==kind then return v end end
          end
          return obj
        end
        rs=node('ReplicatedStorage','ReplicatedStorage','ReplicatedStorage')
        ws=node('Workspace','Workspace','Workspace')
        pl=node('Tester','Player','Players.Tester')
        local services={ReplicatedStorage=rs,Workspace=ws,Players={LocalPlayer=pl},
          HttpService={JSONEncode=function(_,v) return json_encode(v) end}}
        game={PlaceId=123,JobId='job-1',GetService=function(_,n) return services[n] end}
        ''')
    def exec(self,source): return self.lua.execute(source)
    def page(self,index=0,nonce='test'):
        result=self.exec(scan_code(index,nonce))
        values=list(result) if isinstance(result,tuple) else [result]
        assert all(len(v.encode())<500 for v in values)
        return parse_page(wrapped(values),123,index,nonce)


def test_lua_missing_player_gui_does_not_hide_backpack():
    g=LuaGame();g.exec("local bag=node('Backpack','Backpack','Players.Tester.Backpack'); pl.children={bag}; bag.children={node('Pick','Tool','Players.Tester.Backpack.Pick')}")
    page=g.page(); assert page['complete']
    assert page['items'][0]['name']=='Pick'


def test_lua_depth_limit_is_explicitly_partial():
    g=LuaGame();g.exec("local parent=rs; for i=1,9 do local v=node('F'..i,'Folder',parent.path..'.F'..i); parent.children={v};parent=v end; parent.children={node('Hidden','RemoteEvent','hidden')} ")
    page=g.page(); assert page['scanTruncated']; assert not page['complete']


def test_lua_pages_are_frozen_and_nonce_bound():
    g=LuaGame();g.exec("for i=1,6 do rs.children[i]=node('R'..i,'RemoteEvent','ReplicatedStorage.R'..i) end")
    one=g.page();g.exec("rs.children={node('Injected','RemoteEvent','ReplicatedStorage.Injected')}")
    two=g.page(1); assert len(one['items'])==4
    assert [x['name'] for x in two['items']]==['R5','R6'];assert two['complete']
    assert g.page(1,'wrong') is None
    g.exec("game.JobId='other'");assert g.page(1) is None


def test_lua_long_paths_and_collisions_never_become_fake_exact_paths():
    g=LuaGame();g.exec("rs.children={node('Long','RemoteEvent',string.rep('x',141)),node('Same','RemoteEvent','ReplicatedStorage.Same'),node('Same','RemoteEvent','ReplicatedStorage.Same'),node('A.B','RemoteEvent','ReplicatedStorage.A.B')}")
    p=g.page();assert p['items']==[];assert not p['complete']


def test_lua_node_budget_caps_queue_and_reports_partial():
    g=LuaGame();g.exec("for i=1,5600 do ws.children[i]=node('F'..i,'Folder','Workspace.F'..i) end")
    p=g.page();assert p['visited']<=5500;assert not p['complete']


def test_lua_record_cap_prioritizes_observed_remotes():
    g=LuaGame();g.exec("for i=1,70 do ws.children[i]=node('L'..i,'TextLabel','Workspace.L'..i) end;rs.children={node('First','RemoteEvent','ReplicatedStorage.First')}")
    p=g.page();assert p['items'][0]['class']=='RemoteEvent'; assert p['total']==64; assert not p['complete']


def test_inventory_failure_does_not_reuse_a_cached_scan(tmp_path):
    store_snapshot(str(tmp_path),123,[],True)
    pipe=Pipeline(Config(data_dir=str(tmp_path)),object())
    mcp=SimpleNamespace(find_tool=lambda *a:None)
    assert run(pipe._game_intelligence(mcp,GameRef(123),[])) is None


def test_inventory_total_deadline_and_cancel(tmp_path):
    pipe=Pipeline(Config(data_dir=str(tmp_path)),object())
    async def stuck(*a): await asyncio.sleep(60)
    mcp=SimpleNamespace(find_tool=lambda *a:'inspect',arg_key=lambda *a:'code',call_tool=stuck)
    async def check():
        warnings=[]
        with patch('pipeline.SCAN_TIMEOUT',.025):
            assert await pipe._game_intelligence(mcp,GameRef(123),warnings) is None
        assert warnings
        task=asyncio.create_task(pipe._game_intelligence(mcp,GameRef(123),[]))
        await asyncio.sleep(0);task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
    run(check())


@pytest.mark.parametrize('change_during',['poll','stage','recovery'])
def test_selection_change_during_await_never_returns_success(change_during):
    async def check():
        selection={'placeId':123,'requestId':'one'}
        def change(): selection.update(placeId=456,requestId='two')
        async def poll():
            if change_during=='poll':change()
            return {123} if change_during!='recovery' else {456}
        async def stage(_):
            if change_during=='stage':change()
        async def recovery(_):change();return True,'requested'
        with pytest.raises(SwitchSuperseded):
            await wait_for_switch(123,'one',lambda:selection,poll,timeout=.2,interval=.01,
                                  on_stage=stage,on_retry=recovery,retry_after=0)
    run(check())


@pytest.mark.parametrize('stuck_at',['poll','stage','recovery'])
def test_switch_deadline_covers_every_external_callback(stuck_at):
    async def check():
        async def poll():
            if stuck_at=='poll':await asyncio.sleep(60)
            return {999}
        async def stage(_):
            if stuck_at=='stage':await asyncio.sleep(60)
        async def recovery(_):await asyncio.sleep(60)
        with pytest.raises(SwitchTimeout):
            await wait_for_switch(123,'one',lambda:{'placeId':123,'requestId':'one'},poll,
                                  timeout=.025,on_stage=stage,on_retry=recovery,retry_after=0)
    run(check())


def test_remote_contract_requires_identity_and_observed_shapes():
    source='local rs = game:GetService("ReplicatedStorage")\nRemotes.Bid = rs:FindFirstChild("Bid")\nRemotes.Bid:FireServer(12)'
    snap={'placeId':123,'jobId':'job','records':[{'path':'ReplicatedStorage.Bid','name':'Bid','class':'RemoteEvent'}]}
    obs=[{'placeId':123,'jobId':'job','path':'ReplicatedStorage.Bid','class':'RemoteEvent','method':'FireServer','argumentTypes':['number']}]
    assert remote_contract_issues(source,obs,snap)==[]
    assert remote_contract_issues(source,[],snap)
    assert remote_contract_issues(source.replace('(12)','("guess")'),obs,snap)
    assert remote_contract_issues(source.replace('(12)','(dynamicValue)'),obs,snap)
    obs[0]['path']='Workspace.Bid';assert remote_contract_issues(source,obs,snap)


def test_untrusted_prompt_text_cannot_create_typed_contract():
    src='sec:Button({Text="Sell", Callback=function() print("sell") end})'
    report=build_contracts(src,audit_script(src),None)
    assert report[0]['expected_effect'] is None
    assert report[0]['evidence_level']=='unverified'
    assert report[0]['behavior_status']=='not tested'
    assert report[0]['argument_schemas']==[]


def test_hash_locked_history_and_collision_free_exports(tmp_path):
    s=Store(str(tmp_path));s.save_session(new_session(1,11,'Same name',123))
    session=s.append_turn(11,'generate','', 'print(1)',True,1,'provider','model',[])
    assert session['turns'][0]['script_sha256']==hashlib.sha256(b'print(1)').hexdigest()
    Path(s._script_path(11,1)).write_text('print(2)')
    assert s.get_script(11) is None
    a=s.export_script('Same name',123,1,'print(1)')
    b=s.export_script('Same name',456,1,'print(1)')
    c=s.export_script('Same name',123,1,'print(2)')
    assert len({a,b,c})==3


def test_mcp_exact_tools_and_response_ids():
    mcp=MCPClient('http://localhost')
    mcp.tool_defs={'do-not-execute':{},'execute-preview':{},'bridge__get-data-by-code':{'inputSchema':{'properties':{'path':{}}}}}
    assert mcp.find_tool('execute') is None
    assert mcp.find_tool('get-data-by-code')=='bridge__get-data-by-code'
    assert mcp.arg_key('bridge__get-data-by-code','code') is None
    async def check():
        mcp._post=AsyncMock(return_value={'jsonrpc':'2.0','id':999,'result':{}})
        with pytest.raises(MCPError,match='mismatched'):await mcp._request('tools/list')
    run(check())


def test_expired_mcp_tool_is_not_replayed_after_losing_active_client():
    async def check():
        mcp=MCPClient('http://localhost');mcp._post=AsyncMock(side_effect=_SessionGone('gone'))
        mcp.initialize=AsyncMock()
        with pytest.raises(MCPError,match='not replayed'):await mcp.call_tool('execute',{'code':'action()'})
        assert mcp._post.await_count==1
    run(check())


def test_cancelled_provider_call_records_unknown_cost():
    async def check():
        calls=[];client=LLMClient('key','model','http://localhost')
        client.usage_reporter=lambda *a:calls.append(a)
        with patch('llm.aiohttp.ClientSession',side_effect=asyncio.CancelledError):
            with pytest.raises(asyncio.CancelledError):await client.chat([])
        assert len(calls)==1 and calls[0][-1]=={}
    run(check())


def test_internal_fallback_cannot_change_model_during_continuation():
    async def check():
        client=LLMClient('key','first','http://first',fallback_key='key2',fallback_model='second',fallback_url='http://second')
        client._complete=AsyncMock(side_effect=['partial',LLMError('offline'),'wrong model'])
        chain=ChainedLLM([client])
        await chain.chat([])
        with pytest.raises(LLMError):await chain.continue_chat([])
        assert client._complete.await_count==2
        assert all(c.args[2]=='first' for c in client._complete.await_args_list)
    run(check())


def test_global_deadline_releases_owned_run_lock(tmp_path):
    async def check():
        pipe=Pipeline(Config(data_dir=str(tmp_path),max_run_seconds=.025),object())
        @tracked('test')
        async def stuck(self):
            key=self._claim('gen:123')
            try:await asyncio.sleep(60)
            finally:self._release(key)
        with pytest.raises(TimeoutError):await stuck(pipe)
        assert pipe._run_locks=={}
        assert ACTIVE_RUN.get() is None
    run(check())


def test_shared_bridge_is_not_claimed_by_two_games(tmp_path):
    pipe=Pipeline(Config(data_dir=str(tmp_path)),object())
    assert pipe._claim('gen:123')
    assert pipe._claim('gen:456') is None
    pipe._release('gen:123');assert pipe._claim('gen:456')


def test_deterministic_shell_starts_callbacks_and_unloads_without_startup_actions():
    from snowy_shell import assemble,FeatureModule
    source=assemble(123,'Game',[FeatureModule('info','Show place',
        'return {run=function(ctx) runs=runs+1; ctx:every(1,function() ticks=ticks+1 end) end, stop=function() stops=stops+1 end}')])
    assert source==assemble(123,'Game',[FeatureModule('info','Show place',
        'return {run=function(ctx) runs=runs+1; ctx:every(1,function() ticks=ticks+1 end) end, stop=function() stops=stops+1 end}')])
    g=LuaRuntime();g.execute('''
    env={}; callbacks={};threads={};runs=0;stops=0;ticks=0;destroyed=0
    function getgenv() return env end
    warn=function() end;print=function() end
    Enum={KeyCode={RightControl=1}}
    task={defer=function(fn) local t=coroutine.create(fn);threads[#threads+1]=t;return t end,
      wait=function() coroutine.yield() end,cancel=function(t) if coroutine.status(t)~='dead' then coroutine.close(t) end end}
    game={PlaceId=123,HttpGet=function() return '' end}
    win={Destroy=function() destroyed=destroyed+1 end}
    function win:Tab(_) return {Section=function() return {Button=function(_,v) callbacks[#callbacks+1]=v.Callback end} end} end
    loadstring=function() return function() return {Window=function() return win end} end end
    ''')
    g.execute(source)
    assert g.globals().runs==0
    g.execute('callbacks[1](); coroutine.resume(threads[1]); coroutine.resume(threads[1])')
    assert g.globals().runs==1 and g.globals().ticks==1
    g.execute('local old=env.SnowyStudiosUnload; old();old()')
    assert g.globals().destroyed==1 and g.globals().env.SnowyStudiosUnload is None
    assert g.eval("coroutine.status(threads[1])")=='dead'


def test_shell_partial_initialization_cleans_up():
    from snowy_shell import assemble,FeatureModule
    source=assemble(123,'Game',[FeatureModule('bad','Bad','return {run=nil}')])
    g=LuaRuntime();g.execute('''
    env={}; destroyed=0;function getgenv() return env end
    Enum={KeyCode={RightControl=1}};warn=function() end
    game={PlaceId=123,HttpGet=function() return '' end}
    win={Destroy=function() destroyed=destroyed+1 end}
    function win:Tab(_) return {Section=function() return {} end} end
    loadstring=function() return function() return {Window=function() return win end} end end
    ''')
    g.execute(source);assert g.globals().destroyed==1
    assert g.globals().env.SnowyStudiosUnload is None


def test_module_cannot_create_unmanaged_repeat_loop():
    from snowy_shell import assemble,FeatureModule
    with pytest.raises(ValueError):
        assemble(123,'Game',[FeatureModule('bad','Bad','return {run=function() while true do end end}')])


def test_staged_source_install_and_rollback_preserve_protected_files(tmp_path):
    from release_ops import apply,rollback
    stage=tmp_path/'stage';target=tmp_path/'target';stage.mkdir();target.mkdir()
    (stage/'app.py').write_text('new');(target/'app.py').write_text('old')
    (stage/'new.py').write_text('added')
    (target/'.env').write_text('private');(target/'data').mkdir();(target/'data'/'state').write_text('keep')
    sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
    manifest={'schema':1,'files':[{'path':'app.py','before_sha256':sha('old'),'after_sha256':sha('new')},
       {'path':'new.py','before_sha256':None,'after_sha256':sha('added')}]}
    backup=tmp_path/'backup';apply(stage,target,manifest,backup)
    assert (target/'app.py').read_text()=='new'
    assert rollback(target,backup)==2
    assert (target/'app.py').read_text()=='old' and not (target/'new.py').exists()
    assert (target/'.env').read_text()=='private'
    assert (target/'data'/'state').read_text()=='keep'
    assert rollback(target,backup)==0


def test_staging_rejects_newer_production_before_any_write(tmp_path):
    from release_ops import apply
    stage=tmp_path/'stage';target=tmp_path/'target';stage.mkdir();target.mkdir()
    (stage/'app.py').write_text('new');(target/'app.py').write_text('newer-live')
    sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
    manifest={'schema':1,'files':[{'path':'app.py','before_sha256':sha('old'),'after_sha256':sha('new')}]}
    with pytest.raises(ValueError,match='merge first'):apply(stage,target,manifest,tmp_path/'backup')
    assert (target/'app.py').read_text()=='newer-live';assert not (tmp_path/'backup').exists()


@pytest.mark.parametrize('name',['.env','data/state','../other','nested/.venv/a'])
def test_release_rejects_protected_paths(tmp_path,name):
    from release_ops import checked
    with pytest.raises(ValueError):checked(tmp_path,name)


def test_stop_keeps_owner_until_cleanup_completes(tmp_path):
    import discord_app
    async def check():
        entered=asyncio.Event();cleaning=asyncio.Event();finish=asyncio.Event()
        pipe=Pipeline(Config(data_dir=str(tmp_path)),object())
        async def worker():
            key=pipe._claim('gen:123');entered.set()
            try:await asyncio.sleep(60)
            finally:cleaning.set();await finish.wait();pipe._release(key)
        task=asyncio.create_task(worker());await entered.wait()
        bot=SimpleNamespace(_runs={'gen:123':(task,None)},pipeline=pipe)
        real_wait=asyncio.wait
        async def quick_wait(tasks,timeout):return await real_wait(tasks,timeout=.025)
        with patch('discord_app.asyncio.wait',quick_wait):
            assert await discord_app._stop_run(bot,'gen:123')
        assert cleaning.is_set() and 'gen:123' in bot._runs
        assert pipe._claim('gen:456') is None
        finish.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert pipe._run_locks=={}
    run(check())


def test_cancelled_verification_unloads_before_mcp_closes(tmp_path):
    async def check():
        pipe=Pipeline(Config(data_dir=str(tmp_path)),object());loaded=asyncio.Event()
        mcp=AsyncMock();mcp.__aenter__.return_value=mcp
        mcp.find_tool=lambda *a:a[0];mcp.arg_key=lambda *a:'code'
        async def execute(*a):loaded.set();return 'executed'
        mcp.call_tool=AsyncMock(side_effect=execute)
        with patch.object(pipe,'_mcp',return_value=mcp), \
             patch.object(pipe,'_select_client',AsyncMock(return_value=True)), \
             patch.object(pipe,'_probe_place',AsyncMock(return_value=True)), \
             patch.object(pipe,'_snowy_state',AsyncMock(return_value=False)), \
             patch.object(pipe,'_console',AsyncMock(return_value=[])), \
             patch.object(pipe,'_gui_names',AsyncMock(return_value=[])), \
             patch.object(pipe,'_session_fingerprint', AsyncMock(return_value={
                 'place_id':123, 'universe_id':456, 'job_id':'test-job-11'})), \
             patch.object(pipe,'_unload',AsyncMock()) as unload:
            task=asyncio.create_task(pipe._verify('print(1)',GameRef(123),[]))
            await loaded.wait();task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            assert unload.await_count==2
        mcp.__aexit__.assert_awaited_once()
    run(check())


def test_new_selection_blocks_paid_request_before_counting(tmp_path):
    from production import SelectionChanged
    pipe=Pipeline(Config(data_dir=str(tmp_path)),object())
    s=Store(str(tmp_path));one=s.select_game(new_session(1,11,'One',123))
    context=RunContext('generate',place_id=123,selection_request_id=one['requestId'])
    token=ACTIVE_RUN.set(context)
    try:
        s.select_game(new_session(1,22,'Two',456))
        with pytest.raises(SelectionChanged):pipe._before_model_request()
        assert context.provider_requests==0
    finally:ACTIVE_RUN.reset(token)


def test_delivery_rejects_mismatched_lua_hash():
    import discord_app
    from pipeline import Result
    result=Result(GameRef(123),'print(1)','provider',feature_audit={'script_sha256':'0'*64})
    target=SimpleNamespace(send=AsyncMock())
    with pytest.raises(ValueError,match='evidence report'):run(discord_app.post_script(target,result,'generate'))
    target.send.assert_not_called()


def test_failed_candidate_has_hash_and_rejected_provenance(tmp_path):
    pipe=Pipeline(Config(data_dir=str(tmp_path)),object())
    path=Path(pipe._save_failed_candidate(GameRef(123),1,'bad code',['error']))
    report=json.loads(path.with_suffix('.provenance.json').read_text())
    assert report['script_sha256']==hashlib.sha256(b'bad code').hexdigest()
    assert 'rejected' in report['status']


def test_wrapped_controls_are_not_silently_omitted():
    src='''
local function add(section,kind,options) return section[kind](section,options) end
add(sec,"Button",{Text="Broken"})
add(sec,"Toggle",{Text="Working callback",Callback=function(v) print(v) end})
local example = 'add(sec,"Button",{Text="Fake"})'
-- add(sec,"Button",{Text="Comment"})
'''
    audit=audit_script(src)
    assert audit.control_count==2
    assert audit.features[0].static_status=='blocked'
    assert audit.features[1].static_status!='blocked'


def test_supplied_sample_control_inventory_is_no_longer_empty():
    root=Path(__file__).resolve().parents[1]
    for path in root.glob('verified_snowy_*.lua'):
        assert audit_script(path.read_text()).control_count>10


def test_assembled_shell_passes_existing_static_gates():
    from snowy_shell import assemble,FeatureModule
    from pipeline import _script_issues,_preflight_issues
    src=assemble(123,'Game',[FeatureModule('info','Show place','return {run=function(ctx) print(game.PlaceId) end}')])
    assert _script_issues(src)==[]
    assert _preflight_issues(src)==[]
