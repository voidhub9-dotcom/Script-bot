"""Bounded read-only feature-directed Roblox object discovery.

Observations confirm only client-visible object existence/class, never behavior.
The selection terms are sanitized and treated as search data, never executable Lua.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from game_intelligence import parse_page, normalize_records, MAX_RECORDS

STOP = {'auto','automatic','enable','disable','feature','script','roblox','toggle',
        'button','all','the','and','for','with','from','into','that','this','when',
        'please','make','work','game','best','get','give','add','use','using','every'}
MAX_TARGET_PAGES = 8
SCAN_LUA = r'''local http=game:GetService('HttpService')
local env=getgenv()
local page=__PAGE__
local nonce='__NONCE__'
local terms=__TERMS__
local c=env.SBTargetedScanV1
if page==0 then
 local roots={}
 local function push(o) if o then roots[#roots+1]=o end end
 push(game:GetService('ReplicatedStorage'))
 push(game:GetService('Workspace'))
 local p=game:GetService('Players').LocalPlayer
 if p then
  push(p:FindFirstChildOfClass('PlayerGui'))
  push(p:FindFirstChild('Backpack'))
  push(p:FindFirstChild('leaderstats'))
 end
 local classes={RemoteEvent=true,RemoteFunction=true,UnreliableRemoteEvent=true,
   ProximityPrompt=true,ClickDetector=true,Tool=true,ScreenGui=true,
   Frame=true,TextButton=true,ImageButton=true,IntValue=true,
   NumberValue=true,BoolValue=true,StringValue=true}
 local q={} for _,o in ipairs(roots) do q[#q+1]={o,0,false} end
 local pos=1 local visited=0 local incomplete=false local found={}
 local start=os.clock()
 while pos<=#q and visited<3500 do
  if os.clock()-start>0.16 then incomplete=true break end
  local entry=q[pos] pos=pos+1
  local obj,depth,bad=entry[1],entry[2],entry[3]
  visited=visited+1
  local name=string.lower(obj.Name)
  local matched=false
  for _,word in ipairs(terms) do
   if string.find(name,word,1,true) then matched=true break end
  end
  if classes[obj.ClassName] and matched and not bad then
   local ok,path=pcall(function() return obj:GetFullName() end)
   if ok and #path<=140 and #obj.Name<=80 then
    local item=http:JSONEncode({name=obj.Name,class=obj.ClassName,path=path})
    if #item<=440 then
     if #found<32 then found[#found+1]=item else incomplete=true end
    else incomplete=true end
   else incomplete=true end
  end
  local ok,children=pcall(function() return obj:GetChildren() end)
  if not ok then incomplete=true
  elseif depth>=10 then if #children>0 then incomplete=true end
  else
   for _,ch in ipairs(children) do
    if #q>=3500 then incomplete=true break end
    q[#q+1]={ch,depth+1,bad or string.find(ch.Name,'.',1,true)~=nil}
   end
  end
 end
 if pos<=#q then incomplete=true end
 table.sort(found)
 c={nonce=nonce,place=game.PlaceId,job=game.JobId,at=os.clock(),
    records=found,visited=visited,incomplete=incomplete}
 env.SBTargetedScanV1=c
end
if type(c)~='table' or c.nonce~=nonce or c.place~=game.PlaceId or
 c.job~=game.JobId or os.clock()-c.at>25 then return 'SB_TARGET_EXPIRED' end
local start=page*4+1
local n=math.max(0,math.min(4,#c.records-start+1))
local done=start+n>#c.records
local meta={placeId=c.place,page=page,scanId=nonce,jobId=c.job,
 count=n,total=#c.records,complete=done and not c.incomplete,done=done,
 scanTruncated=c.incomplete,visited=c.visited}
local out={'SB_INTEL_V2:'..http:JSONEncode(meta)}
for i=start,start+n-1 do out[#out+1]='SB_INTEL_ITEM:'..c.records[i] end
return unpack(out)
'''


def search_terms(request: str) -> tuple[str, ...]:
    """Sanitize natural-language search request; never interpolate raw user input."""
    if not isinstance(request, str):
        return ()
    words = re.findall(r'[a-zA-Z][a-zA-Z0-9]{2,}', request[:1000].lower())
    return tuple(dict.fromkeys(w for w in words if w not in STOP and len(w)<=32))[:6]


def scan_code(page: int, nonce: str, terms: tuple[str, ...]) -> str:
    if not isinstance(page, int) or not 0 <= page < MAX_TARGET_PAGES:
        raise ValueError('invalid page')
    if not re.fullmatch('[0-9a-f]{16}', nonce):
        raise ValueError('invalid scan nonce')
    if not terms or len(terms)>6 or any(not re.fullmatch('[a-z0-9]{3,32}', t) for t in terms):
        raise ValueError('invalid search terms')
    literal = '{' + ','.join(json.dumps(t) for t in terms) + '}'
    return SCAN_LUA.replace('__PAGE__',str(page)).replace('__NONCE__',nonce).replace('__TERMS__',literal)


async def discover(mcp: Any, place_id: int, request: str, *, timeout_seconds: float = 13.0) -> dict:
    """Search using read-only MCP, strict current session and bounded pagination."""
    import asyncio
    import time
    from mcp_client import MCPError
    terms=search_terms(request)
    if not terms:
        return {'records': [], 'complete': False, 'reason': 'no meaningful search terms'}
    tool=mcp.find_tool('get-data-by-code','data-by-code')
    key=mcp.arg_key(tool,'code','source','script') if tool else None
    if not tool or not key:
        return {'records': [], 'complete': False, 'reason': 'read-only inspection unavailable'}
    nonce=uuid.uuid4().hex[:16]
    deadline=time.monotonic()+timeout_seconds
    pages=[]
    reason='read-only scan incomplete'
    for page in range(MAX_TARGET_PAGES):
        remaining=deadline-time.monotonic()
        if remaining<=0:
            reason='scan deadline exceeded'; break
        try:
            raw=await asyncio.wait_for(mcp.call_tool(tool,{key:scan_code(page,nonce,terms)}),timeout=min(5,remaining))
            parsed=parse_page(raw,place_id,page,nonce)
        except (asyncio.TimeoutError, MCPError, OSError, ValueError):
            parsed=None
        if parsed is None:
            reason='malformed or unavailable scan response';break
        if pages and any(parsed.get(k)!=pages[0].get(k) for k in ('scanId','jobId','total','scanTruncated')):
            reason='scan session changed';break
        if {r['path'] for p in pages for r in p['items']} & {r['path'] for r in parsed['items']}:
            reason='duplicate object paths';break
        pages.append(parsed)
        if parsed['done']:
            reason='complete' if parsed['complete'] else 'scan capped or truncated'
            break
    records=normalize_records(pages)
    return {'records': records, 'complete':bool(pages and pages[-1]['done'] and pages[-1]['complete']),
            'jobId': pages[0]['jobId'] if pages else '', 'placeId':place_id,
            'terms':terms,'reason':reason}


def merge_evidence(existing: dict | None, targeted: dict) -> dict | None:
    """Prefer matching exact paths, but preserve remote priority and session identity."""
    if not existing or not targeted.get('records'):
        return existing
    if existing.get('jobId')!=targeted.get('jobId') or existing.get('placeId')!=targeted.get('placeId'):
        return existing
    seen=set(); merged=[]
    from game_intelligence import REMOTE_CLASSES
    records=targeted['records']+existing.get('records',[])
    # Prefer remotes from both scans, then requested matching objects, then general records.
    ranked=sorted(enumerate(records),key=lambda ir:(ir[1].get('class') not in REMOTE_CLASSES,ir[0]))
    for _,r in ranked:
        if r['path'] not in seen and len(merged)<MAX_RECORDS:
            seen.add(r['path']);merged.append(r)
    return {**existing,'records':merged,'complete':False,
            'targetedDiscovery':{'terms':list(targeted['terms']),'complete':targeted['complete'],
                                'matchCount':len(targeted['records']),'scope':'client-visible matches only'}}
