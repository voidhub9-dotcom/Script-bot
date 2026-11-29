"""Read-only, version-bound client outcome observations.

This module never executes gameplay actions or calls Roblox remotes. Comparisons
are observational evidence, NEVER proof that the selected UI control caused a
change or that its advertised behavior is correct.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from game_intelligence import client_values

MARKER = 'SB_OUTCOME_V1:'
MAX_AGE = 300
MAX_METRICS = 16
# Short output is necessary: bridge may truncate strings around 500 bytes.
READ_ONLY_LUA = r'''local h=game:GetService('HttpService')
local p=game:GetService('Players').LocalPlayer
local values={}
local truncated=false
local function add(n,v)
 if #n>32 or n=='' then return end
 local typ=typeof(v)
 if typ~='number' and typ~='boolean' then return end
 if typ=='number' and (v~=v or math.abs(v)>1e15) then return end
 if #values>=16 then truncated=true return end
 values[#values+1]={n=n,t=typ,v=v}
end
if p then
 local stats=p:FindFirstChild('leaderstats')
 if stats then
  local children=stats:GetChildren()
  table.sort(children,function(a,b) return a.Name<b.Name end)
  for _,obj in ipairs(children) do
   if obj:IsA('NumberValue') or obj:IsA('IntValue') or obj:IsA('BoolValue') then
    local ok,val=pcall(function() return obj.Value end)
    if ok then add('Stat.'..obj.Name,val) end
   end
  end
 end
 local attrs=p:GetAttributes()
 local names={}
 for name in pairs(attrs) do names[#names+1]=name end
 table.sort(names)
 for _,name in ipairs(names) do add('Attr.'..name,attrs[name]) end
 local char=p.Character
 local hum=char and char:FindFirstChildOfClass('Humanoid')
 if hum then
  add('Hum.Health',hum.Health)
  add('Hum.WalkSpeed',hum.WalkSpeed)
 end
end
local payload={place=game.PlaceId,job=game.JobId,stats=values,truncated=truncated}
local out='SB_OUTCOME_V1:'..h:JSONEncode(payload)
while #out>475 and #values>0 do
 table.remove(values)
 payload.truncated=true
 out='SB_OUTCOME_V1:'..h:JSONEncode(payload)
end
return out
'''

def parse_observation(raw: str, expected_place: int) -> dict[str, Any]:
    if not isinstance(raw, str) or len(raw)>20000:
        raise ValueError('invalid bridge response')
    values = client_values(raw)
    matches = [v for v in values if v.startswith(MARKER)]
    if not matches and raw.strip().startswith('\"'):
        try:
            decoded=json.loads(raw.strip())
            if isinstance(decoded,str) and decoded.startswith(MARKER):
                matches=[decoded]
        except ValueError:
            pass
    # Some MCP versions return a plain final line rather than a values object.
    if not matches:
        matches = [v for v in raw.splitlines() if v.startswith(MARKER)]
    if len(matches)!=1 or len(matches[0])>500:
        raise ValueError('observation missing or truncated')
    try:
        obj=json.loads(matches[0][len(MARKER):])
    except (ValueError, TypeError) as exc:
        raise ValueError('malformed observation JSON') from exc
    if (not isinstance(obj, dict) or type(obj.get('place')) is not int
            or obj['place']!=int(expected_place) or not isinstance(obj.get('job'),str)
            or not obj['job'] or len(obj['job'])>100):
        raise ValueError('observation is from the wrong place or has no job ID')
    stats=obj.get('stats')
    if not isinstance(stats,list) or len(stats)>MAX_METRICS:
        raise ValueError('invalid stat list')
    seen=set()
    for entry in stats:
        if not isinstance(entry,dict) or set(entry)!={'n','t','v'}:
            raise ValueError('invalid stat entry')
        name=entry['n']; kind=entry['t']; value=entry['v']
        if not isinstance(name,str) or not 0<len(name)<=32 or name in seen:
            raise ValueError('ambiguous stat name')
        seen.add(name)
        if kind=='boolean':
            if type(value) is not bool: raise ValueError('type mismatch')
        elif kind=='number':
            if type(value) not in (int,float) or abs(value)>1e15 or value!=value:
                raise ValueError('invalid numeric value')
        else:
            raise ValueError('unexpected stat type')
    return {'place':obj['place'],'job':obj['job'],'stats':stats,
            'truncated':bool(obj.get('truncated',False))}


def _safe_path(root: str, channel: int, place: int, script_sha: str, feature_id: str) -> Path:
    if (int(channel)<=0 or int(place)<=0 or not re.fullmatch('[0-9a-f]{64}',script_sha)
            or not re.fullmatch('[A-Za-z0-9_-]{4,128}',feature_id)):
        raise ValueError('invalid observation identity')
    digest=hashlib.sha256(feature_id.encode()).hexdigest()[:20]
    return Path(root)/'outcome_observations'/str(channel)/f'{place}_{script_sha}_{digest}.json'


def _atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.outcome-',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def save_before(root: str, channel: int, place: int, script_sha: str,
                feature_id: str, observation: dict, *, now: float|None=None) -> None:
    if observation.get('place')!=place:
        raise ValueError('wrong game')
    path=_safe_path(root,channel,place,script_sha,feature_id)
    _atomic(path,{'schema':1,'sha':script_sha,'place':place,'channel':channel,
                  'feature':feature_id,'started':time.time() if now is None else now,
                  'before':observation})


def compare_after(root: str, channel: int, place: int, script_sha: str,
                  feature_id: str, observation: dict, *, now: float|None=None) -> dict:
    path=_safe_path(root,channel,place,script_sha,feature_id)
    try:
        doc=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError) as exc:
        raise ValueError('no baseline; run /featurebefore first') from exc
    now=time.time() if now is None else now
    if (doc.get('schema')!=1 or doc.get('sha')!=script_sha or doc.get('place')!=place
            or doc.get('channel')!=channel or doc.get('feature')!=feature_id
            or type(doc.get('started')) not in (int,float)
            or now-doc['started']<0 or now-doc['started']>MAX_AGE):
        raise ValueError('baseline expired or does not match this script and feature')
    before=doc.get('before')
    if (not isinstance(before,dict) or observation.get('place')!=place
            or before.get('place')!=place or observation.get('job')!=before.get('job')):
        raise ValueError('game session changed; capture a new baseline')
    old={x['n']:x for x in before.get('stats',[])}
    new={x['n']:x for x in observation.get('stats',[])}
    changes=[]
    for name in sorted(old.keys() & new.keys()):
        a,b=old[name],new[name]
        if a['t']==b['t'] and a['v']!=b['v']:
            changes.append({'name':name,'before':a['v'],'after':b['v']})
    status=('observed_change' if changes else
            'inconclusive_no_metrics' if not (old.keys() & new.keys()) else
            'no_observed_change')
    verdict={'status':status,
             'changes':changes,'metric_count':len(old.keys() & new.keys()),
             'incomplete':before.get('truncated',False) or observation.get('truncated',False),
             'interpretation':'Correlation only. No proof the tested control caused a change or worked correctly.',
             'script_sha256':script_sha,'feature_id':feature_id,'place_id':place,'job_id':observation['job']}
    _atomic(path.with_suffix('.result.json'),verdict)
    path.unlink(missing_ok=True)
    return verdict


async def capture(pipeline: Any, place: int) -> dict:
    """Use only the read-only inspection tool and only the selected live game."""
    from roblox import GameRef
    import asyncio
    ref=GameRef(place_id=place)
    async with pipeline._mcp() as mcp:
        await mcp.list_tools()
        if not await pipeline._select_client(mcp,ref,[]):
            raise ValueError('the selected game has no connected executor')
        if await pipeline._probe_place(mcp,ref) is not True:
            raise ValueError('game place probe failed')
        tool=mcp.find_tool('get-data-by-code','data-by-code')
        key=mcp.arg_key(tool,'code','source','script') if tool else None
        if not tool or not key:
            raise ValueError('read-only inspection tool unavailable')
        response=await asyncio.wait_for(mcp.call_tool(tool,{key:READ_ONLY_LUA}),timeout=12)
        return parse_observation(response,place)
