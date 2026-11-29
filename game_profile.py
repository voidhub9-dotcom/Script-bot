"""Learn a game from its own client first, then decide features from what was learned.

Three separate stages, each testable on its own:

1. LEARN   - Lua run inside the client (PROFILE_START_LUA) walks the whole visible game in time slices
             and, when asked, runs a bounded ACTIVE PROBE: it fires a few safe interaction points one at a
             time and records what changed and which remotes the game itself called (with arguments).
             The bot polls and pages the result back (PROFILE_STATUS_LUA / PROFILE_PAGE_LUA).
2. ANALYZE - analyze() classifies mechanics (collect, sell, claim, hatch, upgrade, travel, combat ...)
             from names, positions, values and probe effects. Deterministic rules, no model call.
3. DECIDE  - decide() turns evidenced mechanics into a feature plan with exact object paths.

Everything here is client-visible metadata. Names and texts are UNTRUSTED game data: they are
sanitized, length-capped and never executed or fed to a model as instructions. A mechanic is a
well-founded guess from labels and observed effects, not proof of server behavior.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from game_intelligence import client_values as _client_values

_HEX_RUN = re.compile(r'(?<!\\)((?:\\\\)*)((?:\\x[0-9A-Fa-f]{2})+)')


def _unhex(match: re.Match) -> str:
    raw = bytes(int(h, 16) for h in re.findall(r'\\x([0-9A-Fa-f]{2})', match.group(2)))
    text = ''.join('?' if ord(c) < 32 or c in '"\\' else c for c in raw.decode('utf-8', 'replace'))
    return match.group(1) + json.dumps(text)[1:-1]


def client_values(raw: str) -> list[str]:
    """The bridge's values. Some connectors write non-printable bytes as \\xNN, which is not valid JSON
    (a game's icon-font characters in a button label did this on a real server), so those runs are decoded first."""
    if isinstance(raw, str) and '\\x' in raw:
        raw = _HEX_RUN.sub(_unhex, raw)
    return _client_values(raw)


MARKER = 'SB_PROF_PAGE:'
ITEM_MARKER = 'SB_PROF_ITEM:'
STATUS_MARKER = 'SB_PROF_STATUS:'
CONT_MARKER = 'SB_PROF_CONT:'
PAGE_SIZE = 6
MAX_PAGES = 300
MAX_RECORDS = PAGE_SIZE * MAX_PAGES
PER_CALL_TIMEOUT = 9.0
LEARN_TIMEOUT = 150.0
MAX_OBSERVE_SECONDS = 120

REMOTE_CLASSES = {'RemoteEvent', 'RemoteFunction', 'UnreliableRemoteEvent'}
VALUE_CLASSES = {'IntValue', 'NumberValue', 'StringValue', 'BoolValue'}

# Words that make an interaction point unsafe to probe or automate: paid content, irreversible or
# session-ending actions. Matching is on the lowercase label text.
RISKY_WORDS = ('robux', 'gamepass', 'game pass', 'premium', 'vip', 'donat', 'buy', 'purchase', 'shop',
               'store', 'rebirth', 'prestige', 'reset', 'delete', 'remove', 'leave', 'quit', 'exit',
               'report', 'invite', 'trade', 'gift', 'teleport', 'portal', 'warp', 'upgrade',
               'quick play', 'quickplay', 'queue', 'matchmak', 'play now', 'join game', 'new game', 'server hop',
               'travel', 'spectate')
MONETIZED_WORDS = ('robux', 'gamepass', 'game pass', 'premium', 'vip', 'donat', 'developer product')

# --------------------------------------------------------------------------------------- Lua ---

_PRELUDE = r'''local scanId = '__SCAN_ID__'
local g = getgenv()
local http = game:GetService('HttpService')
'''

PROFILE_START_LUA = _PRELUDE + r'''local activeProbe = __ACTIVE__
local DENY = {__DENY__}
local observeSeconds = __OBSERVE__
local readScriptsOn = __SCRIPTS__
local Players = game:GetService('Players')
local player = Players.LocalPlayer
local prior = g.SBProfileV1
if type(prior) == 'table' and prior.running and os.clock() - prior.started < 240 then return 'SB_PROF_BUSY' end
-- What the delivered dump keeps per kind. Candidates are gathered up to CANDIDATES times that and RANKED at
-- the end, so a big game keeps its most useful records (not the first ones found) and every cut is counted.
local CAP = {R=150,P=200,C=100,T=120,B=160,L=60,V=120,A=80,O=40,N=60,S=15,Z=80,W=40,X=20,Y=150,Q=60,U=40,E=40,H=20}
local CANDIDATES = 4
local ORDER = {R=1,P=2,C=3,B=4,X=5,Y=6,Q=7,V=8,O=9,N=10,S=11,Z=12,T=13,L=14,A=15,W=16,U=17,E=18,H=19}
local VERBS = {'buy','sell','collect','claim','equip','upgrade','open','hatch','rebirth','attack','use','craft','pick',
 'grab','harvest','mine','reward','quest','deposit','submit','spin','roll','daily','gift','egg','coin','cash','gem'}
local NOISE = {'ping','analytic','telemetry','log','track','heartbeat','tick','input','cframe','replicate','sync',
 'camera','mouse','chat','sound','fx','effect','anim','vignette','music','look','rotat','orient','footstep','sprint',
 'crouch','stance'}
local RISK = {'robux','gamepass','game pass','premium','vip','donat','buy','purchase','shop','store','rebirth',
 'prestige','reset','delete','remove','leave','quit','exit','report','invite','trade','gift','teleport','portal',
 'warp','upgrade','quick play','quickplay','queue','matchmak','play now','join game','new game','server hop','travel',
 'spectate'}
-- labels that only make sense as the whole label: pressing them starts a match or leaves the current place
local RISK_EXACT = {play=true, join=true, enter=true, start=true, go=true, ready=true, ['play!']=true, ['join game']=true}
local ZONE = {'teleport','portal','warp','door','zone','shop','sell','upgrade','egg','spawn','checkpoint','area','world','lobby'}
local P = {id=scanId, place=game.PlaceId, job=game.JobId, game=game.GameId, state='scanning', running=true,
 started=os.clock(), copyOnly={}, visited=0, truncated=false, dropped=0, counts={}, recs={}, final={}, top={}, topClass={}, pathCount={}, pathOwner={},
 refs={prompts={}, clicks={}, buttons={}, values={}}, hook=false, cut={}, cutAtAdd={}}
g.SBProfileV1 = P

local function clean(value, limit)
 local s = tostring(value == nil and '' or value):gsub('%c', ' ')
 if #s > limit then s = s:sub(1, limit) end
 return s
end
local function round(n) return math.floor((tonumber(n) or 0) + 0.5) end
-- Same resolver the delivered script uses: a path is kept only if it leads back to the same instance.
local function resolveBack(path)
 local node
 local first = true
 for segment in path:gmatch('[^.]+') do
  if first then
   local okS, service = pcall(function() return game:GetService(segment) end)
   node = okS and service or game:FindFirstChild(segment)
   first = false
  else
   node = node and node:FindFirstChild(segment)
  end
  if not node then return nil end
 end
 return node
end
local function hasAny(text, list)
 text = tostring(text or ''):lower()
 for _, word in ipairs(list) do if text:find(word, 1, true) then return true end end
 return false
end
local myPos
do
 local char = player and player.Character
 local root = char and char:FindFirstChild('HumanoidRootPart')
 myPos = root and root.Position
end
local function nearness(f)
 if not myPos or not f.x then return 0 end
 local dx, dz = f.x - myPos.X, f.z - myPos.Z
 local d = math.sqrt(dx * dx + dz * dz)
 if d <= 100 then return 2 elseif d <= 400 then return 1 end
 return 0
end
-- Usefulness of a record when a kind has more candidates than it may keep. Higher is kept first.
local function scoreOf(kind, f)
 local s = 1
 local last = (f.p or ''):match('([^.]+)$') or ''
 if kind == 'R' then
  if hasAny(last, VERBS) then s = s + 3 end
  if hasAny(last, NOISE) then s = s - 2 end
 elseif kind == 'P' then
  if (f.a or '') ~= '' or (f.o or '') ~= '' then s = s + 3 end
  if f.e then s = s + 1 end
  if hasAny((f.a or '') .. ' ' .. (f.o or '') .. ' ' .. last, VERBS) then s = s + 2 end
  s = s + nearness(f)
 elseif kind == 'B' then
  if f.v then s = s + 3 end
  if (f.tx or '') ~= '' then s = s + 2 end
  if hasAny((f.tx or '') .. ' ' .. last, VERBS) then s = s + 2 end
 elseif kind == 'C' or kind == 'T' or kind == 'Z' then
  if hasAny(last .. ' ' .. (f.n or ''), VERBS) then s = s + 2 end
  s = s + nearness(f)
 elseif kind == 'V' then
  if hasAny(last, VERBS) or hasAny(last, {'level','xp','point','token','stat'}) then s = s + 2 end
 end
 return s
end
local floorHint = {}
local installHook -- defined with the probe below; the observation stage uses it too
local activate -- likewise
-- Written to disk BEFORE each control is triggered: if triggering it ends the scan (the player leaves the place and
-- the script dies with it), the next client can read which control it was.
local function crumb(kind, path, label)
 if type(writefile) == 'function' then
  pcall(writefile, 'sb_probe_crumb.txt', scanId .. '|' .. kind .. '|' .. tostring(path) .. '|' .. tostring(label))
 end
end
local function add(kind, fields, inst)
 local n = P.counts[kind] or 0
 local score = scoreOf(kind, fields)
 local full = n >= CAP[kind] * CANDIDATES
 -- a full candidate pool only takes a record that outranks its worst one (cheap check first)
 if full and floorHint[kind] and score <= floorHint[kind] then P.cutAtAdd[kind] = (P.cutAtAdd[kind] or 0) + 1 return false end
 if inst and fields.p then
  local owner = P.pathOwner[fields.p]
  if owner == nil then
   P.pathOwner[fields.p] = inst
   P.pathCount[fields.p] = 1
  elseif owner ~= inst then -- a second DIFFERENT object with this path; the same object seen as two kinds does not count
   P.pathCount[fields.p] = P.pathCount[fields.p] + 1
  end
  if resolveBack(fields.p) ~= inst then
   if kind == 'P' or kind == 'C' or kind == 'T' then
    -- possibly one of several copies of the same named interaction point (e.g. dozens of identical pickups); the
    -- first copy seen is not always the one the path resolves to, so the caller keeps a reference and
    -- pruneDuplicates decides: several objects -> one group record with the copy count, a single one -> dropped
    P.copyOnly[fields.p] = true
    return 'copy'
   end
   P.mismatch = (P.mismatch or 0) + 1
   return false
  end
 end
 fields.t = kind
 local ok, enc = pcall(function() return http:JSONEncode(fields) end)
 if not ok or #enc > 450 then P.dropped = P.dropped + 1 return false end
 if full then
  local worst, worstScore = nil, math.huge
  for index, rec in ipairs(P.recs) do
   if rec[1] == kind and rec[4] < worstScore then worst, worstScore = index, rec[4] end
  end
  floorHint[kind] = worstScore
  P.cutAtAdd[kind] = (P.cutAtAdd[kind] or 0) + 1
  if not worst or score <= worstScore then return false end
  P.recs[worst] = {kind, enc, fields.p, score}
  return true
 end
 P.counts[kind] = n + 1
 P.recs[#P.recs + 1] = {kind, enc, fields.p, score}
 return true
end
local function pathOf(obj)
 local ok, path = pcall(function() return obj:GetFullName() end)
 if ok and type(path) == 'string' and #path <= 200 then return path end
 return nil
end
local function partOf(inst)
 local parent = inst.Parent
 if not parent then return nil end
 if parent:IsA('BasePart') then return parent end
 if parent:IsA('Attachment') and parent.Parent and parent.Parent:IsA('BasePart') then return parent.Parent end
 if parent:IsA('Model') then return parent.PrimaryPart end
 return nil
end
local function xyz(part)
 if not part then return {x=0, y=0, z=0} end
 local p = part.Position
 return {x=round(p.X), y=round(p.Y), z=round(p.Z)}
end
local function ancestry(path)
 local parts = {}
 for seg in tostring(path or ''):gmatch('[^.]+') do parts[#parts + 1] = seg end
 return (parts[#parts - 1] or '') .. ' ' .. (parts[#parts - 2] or '')
end
local function risky(text)
 text = text:lower()
 if RISK_EXACT[text:match('^%s*(.-)%s*$')] then return true end
 for _, word in ipairs(RISK) do if text:find(word, 1, true) then return true end end
 return false
end
local function textOf(btn)
 local text = ''
 if btn:IsA('TextButton') then text = btn.Text end
 if text == '' then
  for _, d in ipairs(btn:GetDescendants()) do
   if d:IsA('TextLabel') and d.Text ~= '' then text = d.Text break end
  end
 end
 return clean(text, 40)
end

local function run()
 local roots = {workspace, game:GetService('ReplicatedStorage')}
 local starterPack = game:GetService('StarterPack')
 if starterPack then roots[#roots + 1] = starterPack end
 local okFirst, first = pcall(function() return game:GetService('ReplicatedFirst') end)
 if okFirst and first then roots[#roots + 1] = first end
 if player then roots[#roots + 1] = player end
 local playerGui = player and player:FindFirstChildOfClass('PlayerGui')
 local stack = {}
 for _, root in ipairs(roots) do stack[#stack + 1] = {root, 0, false, nil} end
 while #stack > 0 do
  if os.clock() - P.started > 45 or P.visited >= 80000 then P.truncated = true break end
  local entry = table.remove(stack)
  local obj, depth, ambiguous, top = entry[1], entry[2], entry[3], entry[4]
  P.visited = P.visited + 1
  if P.visited % 800 == 0 then task.wait() end
  if string.find(obj.Name, '.', 1, true) then ambiguous = true end
  if top then P.top[top] = (P.top[top] or 0) + 1 end
  local cls = obj.ClassName
  local path = (not ambiguous) and pathOf(obj) or nil
  if path then
   if cls == 'RemoteEvent' or cls == 'RemoteFunction' or cls == 'UnreliableRemoteEvent' then
    add('R', {p=path, c=cls}, obj)
   elseif cls == 'ProximityPrompt' then
    local part = partOf(obj)
    local pos = xyz(part)
    local rec = {p=path, a=clean(obj.ActionText, 40), o=clean(obj.ObjectText, 40), h=obj.HoldDuration,
     e=obj.Enabled, d=round(obj.MaxActivationDistance), x=pos.x, y=pos.y, z=pos.z}
    if add('P', rec, obj) then P.refs.prompts[#P.refs.prompts + 1] = {inst=obj, rec=rec, part=part} end
   elseif cls == 'ClickDetector' then
    local part = partOf(obj)
    local pos = xyz(part)
    local rec = {p=path, d=round(obj.MaxActivationDistance), x=pos.x, y=pos.y, z=pos.z}
    if add('C', rec, obj) then P.refs.clicks[#P.refs.clicks + 1] = {inst=obj, rec=rec, part=part} end
   elseif cls == 'TouchTransmitter' then
    local part = obj.Parent
    local ppath = part and pathOf(part)
    if ppath and part:IsA('BasePart') then
     local pos = xyz(part)
     add('T', {p=ppath, n=clean(part.Name, 40), x=pos.x, y=pos.y, z=pos.z, s=round(part.Size.Magnitude)}, part)
    end
   elseif (cls == 'TextButton' or cls == 'ImageButton') and playerGui and obj:IsDescendantOf(playerGui) then
    local visible = obj.Visible and obj.AbsoluteSize.X > 0
    local rec = {p=path, tx=textOf(obj), v=visible and true or false}
    if add('B', rec, obj) then P.refs.buttons[#P.refs.buttons + 1] = {inst=obj, rec=rec} end
   elseif cls == 'TextLabel' and playerGui and obj:IsDescendantOf(playerGui) then
    if obj.Text:find('%d') and #obj.Text <= 24 then add('L', {p=path, tx=clean(obj.Text, 24)}, obj) end
   elseif cls == 'IntValue' or cls == 'NumberValue' or cls == 'StringValue' or cls == 'BoolValue' then
    local owner = (player and obj:IsDescendantOf(player)) or obj:IsDescendantOf(game:GetService('ReplicatedStorage'))
    if owner then
     local okv, value = pcall(function() return obj.Value end)
     if okv then
      local rec = {p=path, c=cls, v=(type(value) == 'number' or type(value) == 'boolean') and value or clean(value, 40)}
      if add('V', rec, obj) then P.refs.values[#P.refs.values + 1] = {inst=obj, path=path} end
     end
    end
   elseif cls == 'BindableEvent' or cls == 'BindableFunction' then
    add('E', {p=path, c=cls}, obj)
   elseif cls == 'Seat' or cls == 'VehicleSeat' then
    pcall(function()
     local pos = xyz(obj)
     add('H', {p=path, c=cls, x=pos.x, y=pos.y, z=pos.z}, obj)
    end)
   elseif cls == 'Tool' then
    add('O', {p=path, n=clean(obj.Name, 40)}, obj)
   elseif cls == 'SpawnLocation' then
    local pos = xyz(obj)
    add('S', {p=path, x=pos.x, y=pos.y, z=pos.z}, obj)
   elseif cls == 'Humanoid' then
    local model = obj.Parent
    if model and model:IsA('Model') and not Players:GetPlayerFromCharacter(model) then
     local mpath = pathOf(model)
     if mpath then
      local pos = xyz(model.PrimaryPart or model:FindFirstChild('HumanoidRootPart'))
      add('N', {p=mpath, n=clean(model.Name, 40), hp=round(obj.Health), m=round(obj.MaxHealth), x=pos.x, y=pos.y, z=pos.z}, model)
     end
    end
   end
   if obj:IsA('BasePart') then
    local lower = obj.Name:lower()
    for _, word in ipairs(ZONE) do
     if lower:find(word, 1, true) then
      local pos = xyz(obj)
      add('Z', {p=path, n=clean(obj.Name, 40), x=pos.x, y=pos.y, z=pos.z}, obj)
      break
     end
    end
   end
  elseif ambiguous then
   P.dropped = P.dropped + 1
  end
  local okc, children = pcall(function() return obj:GetChildren() end)
  if okc then
   for _, child in ipairs(children) do
    stack[#stack + 1] = {child, depth + 1, ambiguous, top or ((obj == workspace) and child.Name or nil)}
    if obj == workspace then P.topClass[child.Name] = child.ClassName end
   end
  end
 end
 -- attributes of the owners that matter: the player, its character and tools, and the places games keep flags
 local owners = {player, player and player.Character, workspace, game:GetService('ReplicatedStorage'),
  game:GetService('Lighting'), player and player:FindFirstChildOfClass('PlayerGui')}
 local okRF, rf = pcall(function() return game:GetService('ReplicatedFirst') end)
 if okRF and rf then owners[#owners + 1] = rf end
 for _, holder in ipairs({player and player:FindFirstChild('Backpack'), player and player.Character}) do
  if holder then
   for _, tool in ipairs(holder:GetChildren()) do
    if tool:IsA('Tool') and #owners < 40 then owners[#owners + 1] = tool end
   end
  end
 end
 for _, owner in ipairs(owners) do
  if owner then
   local okAttr, attrs = pcall(function() return owner:GetAttributes() end)
   local opath = pathOf(owner)
   if okAttr and opath then
    for name, value in pairs(attrs) do
     if type(value) == 'number' or type(value) == 'string' or type(value) == 'boolean' then
      add('A', {p=opath, k=clean(name, 40), v=(type(value) == 'string') and clean(value, 40) or value})
     end
    end
   end
  end
 end
 -- workspace overview
 local tops = {}
 for name, count in pairs(P.top) do tops[#tops + 1] = {name, count} end
 table.sort(tops, function(a, b) return a[2] > b[2] end)
 for i = 1, math.min(#tops, 40) do add('W', {n=clean(tops[i][1], 40), c=clean(P.topClass[tops[i][1]] or '?', 30), k=tops[i][2]}) end
end

-- ------------------------------------------------------------------ windows (closed ones included)
-- A shop, quest or inventory window that is closed still exists as an object tree. Its texts are read
-- WITHOUT opening or clicking anything.
local function readWindows()
 local pg = player and player:FindFirstChildOfClass('PlayerGui')
 if not pg then return end
 local windows = 0
 for _, gui in ipairs(pg:GetChildren()) do
  if gui:IsA('ScreenGui') and windows < CAP.U and not gui.Name:find('Snowy', 1, true) and not gui.Name:find('ScriptBot', 1, true) then
   local gpath = pathOf(gui)
   if gpath then
    local texts, seen = {}, {}
    local okd, descendants = pcall(function() return gui:GetDescendants() end)
    if okd then
     for _, d in ipairs(descendants) do
      if #texts >= 12 then break end
      if d:IsA('TextLabel') or d:IsA('TextButton') then
       local t = clean(d.Text, 22):gsub('^%s+', ''):gsub('%s+$', '')
       if t ~= '' and not seen[t] then seen[t] = true texts[#texts + 1] = t end
      end
     end
    end
    if #texts > 0 then
     windows = windows + 1
     add('U', {p=gpath, vis=gui.Enabled and true or false, tx=texts})
    end
   end
  end
 end
end

-- ------------------------------------------------------------------ the game's own client scripts
-- Reads decompiled source with plain string patterns. The text is DATA: it is never run, only searched for
-- the remote calls the game's scripts make (which remote, which kind of call, which argument expressions).
local VARNAME = '^v_?u?_?%d+$'
local function callName(obj, alias)
 if alias[obj] then return alias[obj], false end
 local quoted = obj:match('%[%s*["\']([^"\']+)["\']%s*%]%s*$')
 if quoted then return quoted, false end
 local last = obj:match('([%w_]+)%s*$')
 if last and (last:match('^v_?u?_?%d+$') or last:match('^p_?u?_?%d+$')) then return last, true end
 return last, false
end
-- Text between the parenthesis at openPos and its matching close, skipping quoted strings.
local function argsAfter(line, openPos)
 local depth, i, quote = 0, openPos, nil
 while i <= #line do
  local ch = line:sub(i, i)
  if quote then
   if ch == '\\' then i = i + 1 elseif ch == quote then quote = nil end
  elseif ch == '"' or ch == "'" then
   quote = ch
  elseif ch == '(' then
   depth = depth + 1
  elseif ch == ')' then
   depth = depth - 1
   if depth == 0 then return line:sub(openPos + 1, i - 1) end
  end
  i = i + 1
 end
 return line:sub(openPos + 1)
end
local function scanSource(src, spath, out)
 local alias = {}
 local lineNo = 0
 for line in (src .. '\n'):gmatch('(.-)\n') do
  local name, expr = line:match('^%s*local%s+([%w_]+)%s*=%s*(.+)$')
  if name and expr then
   local q = expr:match('WaitForChild%(%s*["\']([^"\']+)["\']') or expr:match('FindFirstChild%(%s*["\']([^"\']+)["\']')
    or expr:match('%.([%w_]+)%s*$')
   if q then alias[name] = q end
  end
 end
 local seen = {}
 for line in (src .. '\n'):gmatch('(.-)\n') do
  lineNo = lineNo + 1
  if #out >= 10 then break end
  local function record(kind, nm, args, unresolved)
   if not nm then return end
   local key = kind .. '|' .. nm .. '|' .. (args or '')
   if seen[key] then return end
   seen[key] = true
   out[#out + 1] = {p=spath, k=kind, n=clean(nm, 60), a=clean((args or ''):gsub('^%s+', ''):gsub('%s+$', ''), 80), l=lineNo, u=unresolved and true or nil}
  end
  for _, method in ipairs({{'FireServer', 'F'}, {'InvokeServer', 'I'}}) do
   local s, e = line:find(':' .. method[1] .. '%s*%(')
   if s then
    local before, args = line:sub(1, s - 1), argsAfter(line, e)
    local waited = before:match('WaitForChild%(%s*["\']([^"\']+)["\']%s*%)$') or before:match('FindFirstChild%(%s*["\']([^"\']+)["\']%s*%)$')
    if waited then
     record(method[2], waited, args, false)
    else
     local obj = before:match('([%w_%.%[%]"\']+)$')
     if obj then
      local nm, unresolved = callName(obj, alias)
      record(method[2], nm, args, unresolved)
     end
    end
   end
  end
  for _, signal in ipairs({'OnClientEvent', 'OnClientInvoke'}) do
   local obj = line:match('([%w_%.%[%]"\']+)[%.:]' .. signal)
   if obj then
    local nm, unresolved = callName(obj, alias)
    record('E', nm, '', unresolved)
   end
  end
 end
end
local function readScripts()
 P.state = 'reading'
 local summary = {listed=0, read=0, calls=0, decompile=type(decompile) == 'function', source=type(getscripts) == 'function'}
 P.scriptSummary = summary
 if not readScriptsOn or type(getscripts) ~= 'function' then return end
 local list, seenInst = {}, {}
 local function take(s)
  if typeof(s) ~= 'Instance' or seenInst[s] then return end
  seenInst[s] = true
  if not (s:IsA('LocalScript') or s:IsA('ModuleScript')) then return end
  local path = pathOf(s)
  if not path then return end
  for _, skip in ipairs({'CoreGui', 'RobloxGui', 'CorePackages'}) do if path:find(skip, 1, true) then return end end
  local rank = 3
  if path:find('PlayerGui', 1, true) or path:find('PlayerScripts', 1, true) then rank = 1
  elseif path:find('ReplicatedStorage', 1, true) or path:find('ReplicatedFirst', 1, true) then rank = 2 end
  list[#list + 1] = {inst=s, path=path, rank=rank}
 end
 local okG, scripts = pcall(getscripts)
 if okG and type(scripts) == 'table' then for _, s in ipairs(scripts) do take(s) end end
 if type(getloadedmodules) == 'function' then
  local okM, modules = pcall(getloadedmodules)
  if okM and type(modules) == 'table' then for _, s in ipairs(modules) do take(s) end end
 end
 table.sort(list, function(a, b) if a.rank ~= b.rank then return a.rank < b.rank end return a.path < b.path end)
 summary.listed = #list
 if not summary.decompile then return end
 local started = os.clock()
 for index, entry in ipairs(list) do
  if index > 80 or os.clock() - started > 35 then summary.stoppedEarly = true break end
  local okS, src = pcall(decompile, entry.inst)
  if okS and type(src) == 'string' and #src > 0 then
   summary.read = summary.read + 1
   local found = {}
   pcall(scanSource, #src > 300000 and src:sub(1, 300000) or src, entry.path, found)
   for _, call in ipairs(found) do
    if add('Y', call) then summary.calls = summary.calls + 1 end
   end
  end
  if index % 3 == 0 then task.wait() end
 end
end

-- ------------------------------------------------------------------ passive observation
local function sigOf(args)
 local parts = {}
 for i, a in ipairs(args or {}) do parts[i] = type(a) == 'table' and '$' or tostring(a) end
 return table.concat(parts, ',')
end
local function observe()
 P.state = 'observing'
 local summary = {seconds=observeSeconds, calls=0, triggers=0, hook=false}
 P.observeSummary = summary
 if observeSeconds <= 0 then return end
 local HS = installHook()
 summary.hook = HS ~= nil
 local grouped, order, triggers = {}, {}, {}
 local conn
 local okC, c = pcall(function()
  return game:GetService('ProximityPromptService').PromptTriggered:Connect(function(prompt)
   local pp = pathOf(prompt)
   if pp then triggers[pp] = (triggers[pp] or 0) + 1 end
  end)
 end)
 if okC then conn = c end
 if HS then HS.sink, HS.recording = {}, true end
 -- Nobody has to play: while watching, the learner itself goes to the interaction points the probe did not
 -- touch (nearest first) and triggers them, so the game's own calls show up in the traffic it records.
 local sweep = {}
 local root = player and player.Character and player.Character:FindFirstChild('HumanoidRootPart')
 local home = root and root.CFrame
 if activeProbe and root then
  local function consider(list, labelOf)
   for _, ref in ipairs(list or {}) do
    local label = labelOf(ref.rec):lower()
    if label ~= '' and ref.part and not DENY[ref.rec.p] and not (P.probed and P.probed[ref.inst]) and not risky(label) and not risky(ancestry(ref.rec.p)) then
     local okPos, pos = pcall(function() return ref.part.Position end)
     if okPos and pos then
      sweep[#sweep + 1] = {kind=(list == P.refs.prompts) and 'P' or 'C', inst=ref.inst, part=ref.part, path=ref.rec.p,
                           label=label, d=(pos - root.Position).Magnitude}
     end
    end
   end
  end
  consider(P.refs.prompts, function(r) return r.a ~= '' and r.a or r.o end)
  consider(P.refs.clicks, function(r) return (r.p:match('([^.]+)$') or '') end)
  table.sort(sweep, function(a, b) return a.d < b.d end)
  while #sweep > 40 do sweep[#sweep] = nil end
 end
 summary.swept = 0
 if HS then HS.guard = true end
 local sweepAt = 1
 for step = 1, math.ceil(observeSeconds / 0.5) do
  if sweep[sweepAt] and step % 2 == 1 then
   local target = sweep[sweepAt]
   sweepAt = sweepAt + 1
   pcall(function() root.CFrame = CFrame.new(target.part.Position + Vector3.new(0, 3, 0)) end)
   crumb(target.kind, target.path, target.label)
   if pcall(activate, target) then summary.swept = summary.swept + 1 end
  end
  task.wait(0.5)
  if HS then
   -- drained every step so the sink limit never loses part of a long observation
   for _, call in ipairs(HS.sink) do
    if call.r then
     local sig = call.r .. '|' .. call.m .. '|' .. sigOf(call.a)
     local group = grouped[sig]
     if not group and #order < 120 then
      group = {r=call.r, m=call.m, a=call.a, np=call.np, c=0}
      grouped[sig] = group
      order[#order + 1] = group
     end
     if group then group.c = group.c + 1 end
    end
   end
   HS.sink = {}
  end
 end
 if HS then HS.recording = false HS.guard = false summary.blocked = HS.blocked or 0 end
 if root and home then pcall(function() root.CFrame = home end) end
 if conn then pcall(function() conn:Disconnect() end) end
 table.sort(order, function(a, b) if a.c ~= b.c then return a.c > b.c end return a.r < b.r end)
 for _, group in ipairs(order) do
  summary.calls = summary.calls + group.c
  add('Q', {p=group.r, m=group.m, a=group.a, c=group.c, np=group.np and true or false})
 end
 for path, count in pairs(triggers) do
  summary.triggers = summary.triggers + count
  add('Q', {p=path, m='Triggered', a={}, c=count, np=false})
 end
end

-- A path shared by several objects cannot address any ONE of them safely (which copy is "first" changes between
-- servers). For prompts, click detectors and touch parts - the things a farm acts on - the path is kept as ONE
-- group record carrying the number of copies (cp), so the toolkit can act on every copy. Anything else that
-- shares a path is dropped, as before.
local GROUPABLE = {P=true, C=true, T=true}
local function pruneDuplicates()
 local kept, grouped, seen = {}, 0, {}
 for _, rec in ipairs(P.recs) do
  local copies = rec[3] and P.pathCount[rec[3]] or 0
  if copies > 1 and GROUPABLE[rec[1]] then
   local enc = rec[2]:sub(1, -2) .. ',"cp":' .. copies .. '}'
   if #enc <= 450 then
    rec[2] = enc
    seen[rec[1] .. rec[3]] = true
    grouped = grouped + 1
    kept[#kept + 1] = rec
   else
    P.counts[rec[1]] = P.counts[rec[1]] - 1
    P.mismatch = (P.mismatch or 0) + 1
   end
  elseif copies > 1 then
   P.counts[rec[1]] = P.counts[rec[1]] - 1
   P.mismatch = (P.mismatch or 0) + 1
  else
   kept[#kept + 1] = rec
  end
 end
 -- the copy that was found first may not be the one the path resolves to, so no record exists yet: build it
 for kind, listName in pairs({P='prompts', C='clicks'}) do
  for _, ref in ipairs(P.refs[listName]) do
   local path = ref.rec and ref.rec.p
   local copies = path and P.pathCount[path] or 0
   if copies > 1 and not seen[kind .. path] then
    seen[kind .. path] = true
    local fields = {}
    for key, value in pairs(ref.rec) do fields[key] = value end
    fields.t, fields.cp = kind, copies
    local okEnc, enc = pcall(function() return http:JSONEncode(fields) end)
    if okEnc and #enc <= 450 then
     P.counts[kind] = (P.counts[kind] or 0) + 1
     kept[#kept + 1] = {kind, enc, path, scoreOf(kind, fields)}
     grouped = grouped + 1
    end
   end
  end
 end
 P.recs = kept
 P.groupedPaths = grouped
 for name, list in pairs(P.refs) do
  local keep = {}
  for _, ref in ipairs(list) do
   local path = ref.path or (ref.rec and ref.rec.p)
   local copies = path and P.pathCount[path] or 0
   if (name == 'prompts' or name == 'clicks') and P.copyOnly[path] and copies <= 1 then
    P.mismatch = (P.mismatch or 0) + 1 -- a single object whose path resolves to something else
   elseif copies <= 1 or name == 'prompts' or name == 'clicks' then
    keep[#keep + 1] = ref
   end
  end
  P.refs[name] = keep
 end
end
local function snapshot()
 local s = {}
 for _, ref in ipairs(P.refs.values) do
  local ok, v = pcall(function() return ref.inst.Value end)
  if ok then s[ref.path] = v end
 end
 local bp = player and player:FindFirstChild('Backpack')
 s['#tools'] = bp and #bp:GetChildren() or 0
 local pg = player and player:FindFirstChildOfClass('PlayerGui')
 local open = 0
 if pg then
  for _, gui in ipairs(pg:GetChildren()) do
   if gui:IsA('ScreenGui') and gui.Enabled then open = open + 1 end
  end
 end
 s['#gui'] = open
 return s
end
local function encodeArg(v)
 local t = typeof(v)
 if t == 'number' or t == 'boolean' then return v, false end
 if t == 'string' then return clean(v, 60), false end
 return {['$'] = t}, true
end
local TELEPORT_METHODS = {Teleport=true, TeleportAsync=true, TeleportToPlaceInstance=true, TeleportToPrivateServer=true,
 TeleportToSpawnByName=true, TeleportPartyAsync=true}
installHook = function()
 local HS = g.SBProfileHook
 if type(HS) ~= 'table' then HS = {recording=false, sink={}, installed=false} g.SBProfileHook = HS end
 if HS.installed then return HS end
 if type(hookmetamethod) ~= 'function' or type(getnamecallmethod) ~= 'function' then return nil end
 local old
 local function handler(self, ...)
  local method = getnamecallmethod()
  if HS.guard and TELEPORT_METHODS[method] and typeof(self) == 'Instance' then
   local isTeleport = false
   pcall(function() isTeleport = self.ClassName == 'TeleportService' or self == game:GetService('TeleportService') end)
   if isTeleport then HS.blocked = (HS.blocked or 0) + 1 return nil end
  end
  if HS.recording and (method == 'FireServer' or method == 'InvokeServer') and typeof(self) == 'Instance' then
   local packed = table.pack(...)
   pcall(function()
    if #HS.sink < 40 then
     local args, nonprimitive = {}, false
     for i = 1, math.min(packed.n, 6) do
      local value, np = encodeArg(packed[i])
      args[i] = value
      if np then nonprimitive = true end
     end
     HS.sink[#HS.sink + 1] = {r=pathOf(self), m=method, a=args, np=nonprimitive or packed.n > 6}
    end
   end)
  end
  return old(self, ...)
 end
 old = hookmetamethod(game, '__namecall', newcclosure and newcclosure(handler) or handler)
 HS.installed = true
 return HS
end
activate = function(target)
 if target.kind == 'P' then
  if type(fireproximityprompt) ~= 'function' then return false end
  fireproximityprompt(target.inst)
  return true
 elseif target.kind == 'C' then
  if type(fireclickdetector) ~= 'function' then return false end
  fireclickdetector(target.inst)
  return true
 end
 if type(getconnections) ~= 'function' then return false end
 local fired = false
 for _, signalName in ipairs({'Activated', 'MouseButton1Click'}) do
  local okSig, list = pcall(function() return getconnections(target.inst[signalName]) end)
  if okSig and type(list) == 'table' then
   for _, connection in ipairs(list) do
    if pcall(function() connection:Fire() end) then fired = true end
   end
  end
 end
 return fired
end
local function probe()
 P.state = 'probing'
 local HS = installHook()
 P.hook = HS ~= nil
 local root = player and player.Character and player.Character:FindFirstChild('HumanoidRootPart')
 local home = root and root.CFrame
 local targets, seen = {}, {}
 local function consider(kind, list, labelOf, limit)
  local taken = 0
  for _, ref in ipairs(list) do
   if taken >= limit then break end
   local label = labelOf(ref.rec):lower()
   local key = kind .. label
   if label ~= '' and not seen[key] and not DENY[ref.rec.p] and not risky(label) and not risky(ancestry(ref.rec.p)) and (kind ~= 'B' or ref.rec.v) and (kind == 'B' or ref.part) then
    seen[key] = true
    taken = taken + 1
    targets[#targets + 1] = {kind=kind, inst=ref.inst, part=ref.part, path=ref.rec.p, label=label}
   end
  end
 end
 consider('P', P.refs.prompts, function(r) return r.a ~= '' and r.a or r.o end, 8)
 consider('C', P.refs.clicks, function(r) return (r.p:match('([^.]+)$') or '') end, 3)
 consider('B', P.refs.buttons, function(r) return r.tx end, 4)
 local idle = {}
 if HS then
  HS.sink, HS.recording = {}, true
  task.wait(1.5)
  HS.recording = false
  for _, call in ipairs(HS.sink) do if call.r then idle[call.r] = true end end
 end
 local fired, effects = 0, 0
 P.probed = {}
 if HS then HS.guard = true end
 for _, target in ipairs(targets) do
  P.probed[target.inst] = true
  if os.clock() - P.started > 110 then break end
  if root and target.part then
   pcall(function() root.CFrame = CFrame.new(target.part.Position + Vector3.new(0, 3, 0)) end)
   task.wait(0.3)
  end
  local before = snapshot()
  if HS then HS.sink, HS.recording = {}, true end
  crumb(target.kind, target.path, target.label)
  local okAct, did = pcall(activate, target)
  task.wait(1.3)
  if HS then HS.recording = false end
  local after = snapshot()
  local changes, calls = {}, {}
  for key, value in pairs(after) do
   if before[key] ~= value and #changes < 5 then changes[#changes + 1] = {p=key, o=clean(before[key], 24), n=clean(value, 24)} end
  end
  if HS then
   for _, call in ipairs(HS.sink) do
    if call.r and not idle[call.r] and not hasAny(call.r:match('([^.]+)$'), NOISE) and #calls < 3 then calls[#calls + 1] = call end
   end
  end
  local rec = {k=target.kind, p=target.path, l=clean(target.label, 40), nf=not (okAct and did)}
  if okAct and did then fired = fired + 1 end
  rec.d = changes
  rec.c = calls
  if #changes > 0 or #calls > 0 then effects = effects + 1 end
  local okAdd = add('X', rec)
  if not okAdd then
   -- shrink until it fits: drop call arguments first, then details
   for _, call in ipairs(calls) do call.a = nil end
   if not add('X', rec) then rec.c, rec.d = {}, {} add('X', rec) end
  end
 end
 if root and home then pcall(function() root.CFrame = home end) end
 P.probeSummary = {targets=#targets, fired=fired, effects=effects, hook=P.hook, blocked=HS and HS.blocked or 0}
end
local function finalize()
 -- keep the most useful CAP[kind] records of each kind and count what was cut (never silently)
 local byKind = {}
 for _, rec in ipairs(P.recs) do
  byKind[rec[1]] = byKind[rec[1]] or {}
  table.insert(byKind[rec[1]], rec)
 end
 local kept = {}
 for kind, list in pairs(byKind) do
  table.sort(list, function(a, b)
   if a[4] ~= b[4] then return a[4] > b[4] end
   return a[2] < b[2]
  end)
  for i, rec in ipairs(list) do
   if i <= CAP[kind] then kept[#kept + 1] = rec else P.cut[kind] = (P.cut[kind] or 0) + 1 end
  end
 end
 for kind, n in pairs(P.cutAtAdd) do P.cut[kind] = (P.cut[kind] or 0) + n end
 P.counts = {}
 for _, rec in ipairs(kept) do P.counts[rec[1]] = (P.counts[rec[1]] or 0) + 1 end
 table.sort(kept, function(a, b)
  if ORDER[a[1]] ~= ORDER[b[1]] then return ORDER[a[1]] < ORDER[b[1]] end
  if a[4] ~= b[4] then return a[4] > b[4] end
  return a[2] < b[2]
 end)
 for i, rec in ipairs(kept) do P.final[i] = rec[2] end
 P.recs = nil
 P.refs = nil
 P.state = 'done'
 P.running = false
end
task.spawn(function()
 local ok, err = pcall(function()
  run()
  pcall(readWindows)
  pruneDuplicates()
  readScripts()
  if __ACTIVE__ then probe() end
  observe()
 end)
 if not ok then P.error = clean(err, 200) end
 local okFinal = pcall(finalize)
 if not okFinal then P.state = 'failed' P.running = false end
 if not ok then P.state = 'failed' end
end)
return 'SB_PROF_STARTED:' .. scanId
'''

PROFILE_STATUS_LUA = _PRELUDE + r'''local P = g.SBProfileV1
if type(P) ~= 'table' or P.id ~= scanId then return 'SB_PROF_EXPIRED' end
local enc = 'SB_PROF_STATUS:' .. http:JSONEncode({state=P.state, visited=P.visited, truncated=P.truncated and true or false,
 total=#P.final, counts=P.counts, placeId=P.place, gameId=P.game, jobId=P.job, elapsed=math.floor((os.clock() - P.started) * 10) / 10,
 dropped=P.dropped, mismatch=P.mismatch or 0, grouped=P.groupedPaths or 0, probe=P.probeSummary, error=P.error, cut=P.cut, scripts=P.scriptSummary,
 observe=P.observeSummary})
-- Some connectors clip every returned string (the Delta mobile connector at 500 characters), so the status is
-- returned as several short values and joined by the reader. Cuts never fall inside a UTF-8 character.
local out, from = {}, 1
while from <= #enc do
 local to = math.min(from + 379, #enc)
 while to < #enc do
  local b = enc:byte(to + 1)
  if b and b >= 128 and b < 192 then to = to - 1 else break end
 end
 out[#out + 1] = (from == 1 and '' or 'SB_PROF_CONT:') .. enc:sub(from, to)
 from = to + 1
end
return unpack(out)
'''

PROFILE_PAGE_LUA = _PRELUDE + r'''local page = __PAGE__
local P = g.SBProfileV1
if type(P) ~= 'table' or P.id ~= scanId or P.state ~= 'done' then return 'SB_PROF_EXPIRED' end
local first = page * 6 + 1
local count = math.max(0, math.min(6, #P.final - first + 1))
local out = {'SB_PROF_PAGE:' .. http:JSONEncode({placeId=P.place, jobId=P.job, page=page, count=count, total=#P.final,
 done=(first + count > #P.final), scanId=scanId})}
for i = first, first + count - 1 do out[#out + 1] = 'SB_PROF_ITEM:' .. P.final[i] end
return unpack(out)
'''


def _check_scan_id(scan_id: str) -> None:
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,32}', scan_id):
        raise ValueError('invalid scan ID')


def start_code(scan_id: str, active: bool, observe_seconds: int = 0, read_scripts: bool = True,
               deny: tuple | list = ()) -> str:
    _check_scan_id(scan_id)
    if type(observe_seconds) is not int or not 0 <= observe_seconds <= MAX_OBSERVE_SECONDS:
        raise ValueError('invalid observation length')
    entries = ','.join(f"['{d}']=true" for d in deny[:MAX_DENIED] if safe_deny_path(d))
    return (PROFILE_START_LUA.replace('__SCAN_ID__', scan_id).replace('__ACTIVE__', 'true' if active else 'false')
            .replace('__DENY__', entries)
            .replace('__OBSERVE__', str(observe_seconds)).replace('__SCRIPTS__', 'true' if read_scripts else 'false'))


MAX_DENIED = 60
_DENY_PATH = re.compile(r"[ -&(-\[\]-~]{1,200}")   # printable ASCII except ' and \\, so it sits safely in a Lua string


def safe_deny_path(value: Any) -> bool:
    return isinstance(value, str) and _DENY_PATH.fullmatch(value) is not None


CRUMB_LUA = _PRELUDE + r'''
if type(readfile) ~= 'function' then return 'SB_PROF_NOCRUMB' end
local ok, text = pcall(readfile, 'sb_probe_crumb.txt')
if not ok or type(text) ~= 'string' then return 'SB_PROF_NOCRUMB' end
return 'SB_PROF_CRUMB:' .. text:sub(1, 300)
'''


def crumb_code() -> str:
    return CRUMB_LUA.replace('__SCAN_ID__', 'none')


def parse_crumb(raw: str, scan_id: str) -> dict | None:
    """The control the dead scan was about to trigger, or None. Only this scan's own record is believed."""
    values = client_values(raw)
    if len(values) != 1 or not values[0].startswith('SB_PROF_CRUMB:'):
        return None
    parts = values[0][len('SB_PROF_CRUMB:'):].split('|', 3)
    if len(parts) != 4 or parts[0] != scan_id or parts[1] not in ('P', 'C', 'B') or not safe_deny_path(parts[2]):
        return None
    return {'kind': parts[1], 'path': parts[2], 'label': scrub(parts[3], 40)}


DENY_FILE = 'profile_deny.json'


def load_denied(data_dir: str, place_id: int) -> list[str]:
    try:
        raw = json.loads((Path(data_dir) / DENY_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    entries = raw.get(str(place_id)) if isinstance(raw, dict) else None
    return [e for e in entries if safe_deny_path(e)][:MAX_DENIED] if isinstance(entries, list) else []


def add_denied(data_dir: str, place_id: int, path: str) -> list[str]:
    """Remember a control whose triggering ended a scan, so the next scan of this place never touches it."""
    if not safe_deny_path(path):
        return load_denied(data_dir, place_id)
    try:
        raw = json.loads((Path(data_dir) / DENY_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    entries = [e for e in raw.get(str(place_id), []) if safe_deny_path(e)]
    if path not in entries:
        entries.append(path)
    raw[str(place_id)] = entries[-MAX_DENIED:]
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    _write_json_atomic(root / DENY_FILE, raw)
    return raw[str(place_id)]


def status_code(scan_id: str) -> str:
    _check_scan_id(scan_id)
    return PROFILE_STATUS_LUA.replace('__SCAN_ID__', scan_id)


def page_code(page: int, scan_id: str) -> str:
    _check_scan_id(scan_id)
    if type(page) is not int or not 0 <= page < MAX_PAGES:
        raise ValueError('invalid profile page')
    return PROFILE_PAGE_LUA.replace('__SCAN_ID__', scan_id).replace('__PAGE__', str(page))


# ------------------------------------------------------------------------------------ parsing ---

_CTRL = re.compile(r'[\x00-\x1f\x7f]')
_VARNAME = re.compile(r'^[vp]_?u?_?\d+$')


def scrub(value: Any, limit: int = 60) -> str:
    """Untrusted game text: no control characters, bounded length."""
    return _CTRL.sub(' ', str(value))[:limit]


def _num(value: Any, lo: float = -1e7, hi: float = 1e7) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or not lo <= value <= hi:
        return None
    return float(value)


def _path(value: Any) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= 200 and not _CTRL.search(value):
        return value
    return None


def _xyz(raw: dict) -> dict | None:
    out = {}
    for key in 'xyz':
        n = _num(raw.get(key))
        if n is None:
            return None
        out[key] = n
    return out


def _args(value: Any) -> list | None:
    if not isinstance(value, list) or len(value) > 6:
        return None
    out = []
    for item in value:
        if isinstance(item, bool) or isinstance(item, (int, float)):
            if isinstance(item, float) and not math.isfinite(item):
                return None
            out.append(item)
        elif isinstance(item, str):
            out.append(scrub(item, 60))
        elif isinstance(item, dict) and set(item) == {'$'} and isinstance(item['$'], str):
            out.append({'$': scrub(item['$'], 20)})
        else:
            return None
    return out


def _copies(raw: dict, rec: dict) -> None:
    """How many objects share this record's path (a group of identical pickups); absent for a single object."""
    copies = raw.get('cp')
    if type(copies) is int and 2 <= copies <= 100_000:
        rec['cp'] = copies


def validate_record(raw: Any) -> dict | None:
    """Return a clean copy of one record, or None. Unknown keys are dropped, never trusted."""
    kind_raw = raw.get('t') if isinstance(raw, dict) else None
    if not isinstance(kind_raw, str) or len(kind_raw) != 1 or kind_raw not in 'RPCTBLVAONSZWXYQUEH':
        return None
    kind = raw['t']
    rec: dict[str, Any] = {'t': kind}
    if kind == 'W':
        if not isinstance(raw.get('n'), str) or type(raw.get('k')) is not int or raw['k'] < 0:
            return None
        rec.update(n=scrub(raw['n'], 40), c=scrub(raw.get('c', '?'), 30), k=raw['k'])
        return rec
    if kind == 'A':
        path, key = _path(raw.get('p')), raw.get('k')
        value = raw.get('v')
        if not path or not isinstance(key, str) or not isinstance(value, (str, int, float, bool)):
            return None
        rec.update(p=path, k=scrub(key, 40), v=scrub(value, 40) if isinstance(value, str) else value)
        return rec
    path = _path(raw.get('p'))
    if not path:
        return None
    rec['p'] = path
    if kind == 'Y':
        line = raw.get('l')
        if raw.get('k') not in ('F', 'I', 'E') or type(line) is not int or not 0 <= line <= 1_000_000:
            return None
        name = scrub(raw.get('n', ''), 60).strip()
        if not name:
            return None
        rec.update(k=raw['k'], n=name, a=scrub(raw.get('a', ''), 80), l=line,
                   u=bool(raw.get('u')) or bool(_VARNAME.match(name)))
        return rec
    if kind == 'Q':
        count = raw.get('c')
        args = _args(raw.get('a', []))
        if raw.get('m') not in ('FireServer', 'InvokeServer', 'Triggered') or type(count) is not int \
                or not 1 <= count <= 10_000_000 or args is None:
            return None
        rec.update(m=raw['m'], c=count, a=args, np=bool(raw.get('np')) or any(isinstance(a, dict) for a in args))
        return rec
    if kind == 'U':
        texts = raw.get('tx')
        if not isinstance(texts, list) or not 0 < len(texts) <= 12 or not all(isinstance(t, str) for t in texts) \
                or not isinstance(raw.get('vis'), bool):
            return None
        rec.update(vis=raw['vis'], tx=[scrub(t, 22) for t in texts])
        return rec
    if kind == 'E':
        if raw.get('c') not in ('BindableEvent', 'BindableFunction'):
            return None
        rec['c'] = raw['c']
        return rec
    if kind == 'H':
        pos = _xyz(raw)
        if pos is None or raw.get('c') not in ('Seat', 'VehicleSeat'):
            return None
        rec.update(c=raw['c'], **pos)
        return rec
    if kind == 'R':
        if raw.get('c') not in REMOTE_CLASSES:
            return None
        rec['c'] = raw['c']
    elif kind == 'P':
        pos, hold, dist = _xyz(raw), _num(raw.get('h'), 0, 1000), _num(raw.get('d'), 0, 1e5)
        if pos is None or hold is None or dist is None or not isinstance(raw.get('e'), bool):
            return None
        rec.update(a=scrub(raw.get('a', ''), 40), o=scrub(raw.get('o', ''), 40), h=hold, e=raw['e'], d=dist, **pos)
        _copies(raw, rec)
    elif kind == 'C':
        pos, dist = _xyz(raw), _num(raw.get('d'), 0, 1e5)
        if pos is None or dist is None:
            return None
        rec.update(d=dist, **pos)
        _copies(raw, rec)
    elif kind == 'T':
        pos, size = _xyz(raw), _num(raw.get('s'), 0, 1e5)
        if pos is None or size is None:
            return None
        rec.update(n=scrub(raw.get('n', ''), 40), s=size, **pos)
        _copies(raw, rec)
    elif kind == 'B':
        if not isinstance(raw.get('v'), bool):
            return None
        rec.update(tx=scrub(raw.get('tx', ''), 40), v=raw['v'])
    elif kind == 'L':
        rec['tx'] = scrub(raw.get('tx', ''), 24)
    elif kind == 'V':
        value = raw.get('v')
        if raw.get('c') not in VALUE_CLASSES or not isinstance(value, (str, int, float, bool)):
            return None
        if isinstance(value, float) and not math.isfinite(value):
            return None
        rec.update(c=raw['c'], v=scrub(value, 40) if isinstance(value, str) else value)
    elif kind == 'O':
        rec['n'] = scrub(raw.get('n', ''), 40)
    elif kind == 'N':
        pos, hp, mhp = _xyz(raw), _num(raw.get('hp'), 0, 1e9), _num(raw.get('m'), 0, 1e9)
        if pos is None or hp is None or mhp is None:
            return None
        rec.update(n=scrub(raw.get('n', ''), 40), hp=hp, m=mhp, **pos)
    elif kind in 'SZ':
        pos = _xyz(raw)
        if pos is None:
            return None
        rec.update(n=scrub(raw.get('n', ''), 40), **pos)
    elif kind == 'X':
        if raw.get('k') not in ('P', 'C', 'B') or not isinstance(raw.get('d'), list) or not isinstance(raw.get('c'), list):
            return None
        details = []
        for d in raw['d'][:5]:
            dp = _path(d.get('p')) if isinstance(d, dict) else None
            if dp:
                details.append({'p': dp, 'o': scrub(d.get('o', ''), 24), 'n': scrub(d.get('n', ''), 24)})
        calls = []
        for c in raw['c'][:3]:
            if not isinstance(c, dict) or c.get('m') not in ('FireServer', 'InvokeServer'):
                continue
            remote = _path(c.get('r'))
            args = _args(c.get('a', []))
            if remote and args is not None:
                calls.append({'r': remote, 'm': c['m'], 'a': args, 'np': bool(c.get('np'))
                              or any(isinstance(a, dict) for a in args)})
        rec.update(k=raw['k'], l=scrub(raw.get('l', ''), 40), nf=bool(raw.get('nf')), d=details, c=calls)
    return rec


def parse_status(raw: str, expected_place: int, scan_id: str) -> dict | None:
    values = client_values(raw)
    if not values or not values[0].startswith(STATUS_MARKER) or len(values) > 40:
        return None
    pieces = [values[0][len(STATUS_MARKER):]]
    for value in values[1:]:
        if not value.startswith(CONT_MARKER):
            return None
        pieces.append(value[len(CONT_MARKER):])
    try:
        data = json.loads(''.join(pieces))
    except ValueError:
        return None
    if (not isinstance(data, dict) or data.get('placeId') != expected_place
            or data.get('state') not in ('scanning', 'reading', 'probing', 'observing', 'done', 'failed')
            or type(data.get('total')) is not int or not 0 <= data['total'] <= MAX_RECORDS):
        return None
    cut = data.get('cut')
    data['cut'] = ({str(k): v for k, v in cut.items() if isinstance(k, str) and type(v) is int and v >= 0}
                   if isinstance(cut, dict) else {})
    for key in ('scripts', 'observe'):
        if not isinstance(data.get(key), dict):
            data[key] = {}
    return data


def parse_page(raw: str, expected_place: int, page: int, scan_id: str) -> dict | None:
    values = client_values(raw)
    if not values or not values[0].startswith(MARKER):
        return None
    try:
        meta = json.loads(values[0][len(MARKER):])
        if (not isinstance(meta, dict) or meta.get('placeId') != expected_place or meta.get('page') != page
                or meta.get('scanId') != scan_id or type(meta.get('total')) is not int
                or not 0 <= meta['total'] <= MAX_RECORDS or type(meta.get('done')) is not bool
                or type(meta.get('count')) is not int):
            return None
        items = []
        for value in values[1:]:
            if not value.startswith(ITEM_MARKER):
                return None
            rec = validate_record(json.loads(value[len(ITEM_MARKER):]))
            if rec is None:
                return None  # one malformed record means the page cannot be trusted
            items.append(rec)
        expected = max(0, min(PAGE_SIZE, meta['total'] - page * PAGE_SIZE))
        if len(items) != expected or meta['count'] != expected or meta['done'] != (page * PAGE_SIZE + expected >= meta['total']):
            return None
        meta['items'] = items
        return meta
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------------------------------ analysis ---

# (id, label, spends in-game currency, regex over lowercase label text). First match wins, in this order.
MECHANICS: tuple[tuple[str, str, bool, str], ...] = (
    ('sell', 'Sell', False, r'sell|deposit|cash ?in|trade ?in|exchange|turn ?in|bank'),
    ('claim', 'Claim rewards', False, r'claim|reward|daily|gift|bonus|quest|redeem|free|collect all'),
    ('hatch', 'Open eggs / crates', True, r'egg|hatch|crate|case|spin|roll|gacha|summon|pull|open'),
    ('upgrade', 'Upgrade / buy with in-game currency', True, r'upgrade|buy|purchase|unlock|rebirth|prestige|evolve|craft|merge|enhance|level ?up|train|boost'),
    ('collect', 'Collect / gather', False, r'collect|pick ?up|grab|take|coin|cash|money|gem|crystal|orb|loot|drop|chest|harvest|gather|mine|dig|chop|fish|catch|ore|wood'),
    ('travel', 'Travel points', False, r'teleport|portal|warp|world|area|zone|door|enter|elevator|lobby|spawn'),
)
CURRENCY_WORDS = re.compile(r'cash|coin|money|gem|gold|point|credit|token|bux|dollar|diamond|crystal|stud|kill|level|xp|rebirth', re.I)
_MAX_TARGETS = 24


@dataclass
class Mechanic:
    id: str
    label: str
    spends: bool
    confidence: float = 0.0
    prompts: list[str] = field(default_factory=list)
    clicks: list[str] = field(default_factory=list)
    touches: list[str] = field(default_factory=list)
    buttons: list[str] = field(default_factory=list)
    multi: list[str] = field(default_factory=list)   # target paths shared by several identical objects
    evidence: list[str] = field(default_factory=list)
    effects: list[str] = field(default_factory=list)
    remotes: list[str] = field(default_factory=list)  # remotes this mechanic's name matches (script or observation backed)

    @property
    def verified(self) -> bool:
        """True only when the probe watched a target of this mechanic visibly do something."""
        return bool(self.effects)

    @property
    def target_count(self) -> int:
        return len(self.prompts) + len(self.clicks) + len(self.touches) + len(self.buttons)


@dataclass
class Analysis:
    place_id: int
    counts: dict[str, int]
    currencies: list[str]
    mechanics: list[Mechanic]
    locations: list[dict]
    enemies: list[dict]
    tools: list[str]
    remotes: int
    monetized: int
    replays: list[dict]
    probe: dict
    top_areas: list[dict]
    complete: bool
    remote_facts: dict = field(default_factory=dict)   # remote path -> call sites read from scripts / observed calls
    windows: list[dict] = field(default_factory=list)  # UI windows read without opening them
    seats: int = 0
    bindables: int = 0
    scan: dict = field(default_factory=dict)           # scan-side summaries: scripts read, observation, ranked cuts
    memory: dict = field(default_factory=dict)         # earlier runs for this place
    vocab_updates: dict = field(default_factory=dict)  # words whose mechanic was proven by an observed effect


def _text_of(rec: dict) -> str:
    kind = rec['t']
    last = rec['p'].rsplit('.', 1)[-1]
    parent = rec['p'].rsplit('.', 2)[-2] if rec['p'].count('.') >= 2 else ''
    if kind == 'P':
        return f"{rec['a']} {rec['o']} {last} {parent}".lower()
    if kind == 'B':
        return f"{rec['tx']} {last}".lower()
    if kind == 'T':
        return f"{rec['n']} {parent}".lower()
    return f"{last} {parent}".lower()


_STOPWORDS = frozenset(('the', 'and', 'for', 'all', 'now', 'button', 'frame', 'text', 'label', 'gui', 'part', 'model',
                        'folder', 'prompt', 'new', 'old', 'big', 'small'))
_MECH_IDS = frozenset(m[0] for m in MECHANICS)
_NOISE_REMOTE = re.compile(r'ping|analytic|telemetry|log|track|heartbeat|tick|input|cframe|replicat|sync|camera|mouse|'
                           r'chat|sound|fx|effect|anim|vignette|music|look|rotat|orient|footstep|sprint|crouch|stance')


def _vocab_classify(text: str, vocab: dict) -> str | None:
    votes: dict[str, int] = {}
    for word in set(re.findall(r'[a-z]{3,}', text)):
        entry = vocab.get(word)
        if not isinstance(entry, dict):
            continue
        counts = {k: v for k, v in entry.items() if k in _MECH_IDS and type(v) is int and v > 0}
        total = sum(counts.values())
        if total < 2:
            continue
        mid, top = max(counts.items(), key=lambda kv: kv[1])
        if top / total >= 0.7:
            votes[mid] = votes.get(mid, 0) + top
    if not votes:
        return None
    mid, score = max(votes.items(), key=lambda kv: kv[1])
    return mid if score >= 2 else None


def classify(text: str, vocab: dict | None = None) -> str | None:
    """Mechanic for a label: the built-in word rules first, then words other games proved (the vocabulary)."""
    for mid, _, _, pattern in MECHANICS:
        if re.search(pattern, text):
            return mid
    if vocab:
        return _vocab_classify(text, vocab)
    return None


def remote_facts(records: list[dict]) -> dict[str, dict]:
    """What is known about each remote: where the game's own scripts call it, and calls actually observed.

    Script call sites are matched to remotes by NAME (the last path segment) and only when exactly one remote
    has that name; a call whose remote was an unresolved decompiler variable is never attached to anything.
    """
    facts: dict[str, dict] = {r['p']: {'class': r['c'], 'sites': [], 'observed': []} for r in records if r['t'] == 'R'}
    by_name: dict[str, list[str]] = {}
    for path in facts:
        by_name.setdefault(path.rsplit('.', 1)[-1], []).append(path)
    for rec in records:
        if rec['t'] == 'Y' and not rec['u']:
            paths = by_name.get(rec['n'], [])
            if len(paths) != 1:
                continue  # no remote of that name, or several (Speed Potion.RemoteEvent, Energy Drink.RemoteEvent): not attributable
            sites = facts[paths[0]]['sites']
            if len(sites) < 6:
                sites.append({'script': rec['p'], 'kind': rec['k'], 'args': rec['a'], 'line': rec['l']})
        elif rec['t'] == 'Q' and rec['m'] in ('FireServer', 'InvokeServer') and rec['p'] in facts:
            observed = facts[rec['p']]['observed']
            if len(observed) < 4:
                observed.append({'method': rec['m'], 'args': rec['a'], 'count': rec['c'], 'np': rec['np']})
    return facts


def analyze(records: list[dict], place_id: int, *, complete: bool = True, probe: dict | None = None,
            vocab: dict | None = None, scan: dict | None = None, memory: dict | None = None) -> Analysis:
    counts: dict[str, int] = {}
    for rec in records:
        counts[rec['t']] = counts.get(rec['t'], 0) + 1
    mechanics = {mid: Mechanic(mid, label, spends) for mid, label, spends, _ in MECHANICS}
    monetized = 0
    effects_by_path: dict[str, dict] = {x['p']: x for x in records if x['t'] == 'X'}
    for rec in records:
        if rec['t'] not in 'PCTB':
            continue
        text = _text_of(rec)
        if any(w in text for w in MONETIZED_WORDS):
            monetized += 1
            continue
        if rec['t'] == 'P' and not rec['e']:
            continue
        if rec['t'] == 'B' and not rec['v']:
            continue
        mid = classify(text, vocab)
        if not mid:
            continue
        mech = mechanics[mid]
        bucket = {'P': mech.prompts, 'C': mech.clicks, 'T': mech.touches, 'B': mech.buttons}[rec['t']]
        if len(bucket) < _MAX_TARGETS:
            bucket.append(rec['p'])
            if rec.get('cp'):
                mech.multi.append(rec['p'])
    # effects the probe actually observed
    replays: list[dict] = []
    vocab_updates: dict[str, str] = {}
    for x in effects_by_path.values():
        label_text = f"{x['l']} {x['p'].rsplit('.', 1)[-1]}".lower()
        mid = classify(label_text, vocab)
        if not mid:
            continue
        mech = mechanics[mid]
        earlier = ' (seen in an earlier run)' if x.get('carried') else ''
        if x['d'] or x['c']:
            for word in re.findall(r'[a-z]{3,}', label_text):
                if word not in _STOPWORDS:
                    vocab_updates[word] = mid
        if x['d']:
            d = x['d'][0]
            mech.effects.append(f"{x['l']}: {d['p'].rsplit('.', 1)[-1]} {d['o']} -> {d['n']}{earlier}")
        for call in x['c']:
            mech.effects.append(f"{x['l']}: {call['m']} {call['r'].rsplit('.', 1)[-1]}{earlier}")
            if not call['np'] and len(replays) < 6 and not any(r['remote'] == call['r'] and r['args'] == call['a'] for r in replays):
                replays.append({'id': f"replay{len(replays) + 1}", 'label': x['l'], 'mechanic': mid, 'remote': call['r'],
                                'method': call['m'], 'args': call['a'],
                                'evidence': f"seen when '{x['l']}' was fired"})
    # remotes: what the game's own scripts and the observed traffic say about them (by name, never guessed)
    facts = remote_facts(records)
    for path, fact in facts.items():
        name = path.rsplit('.', 1)[-1]
        if _NOISE_REMOTE.search(name.lower()) or not (fact['sites'] or fact['observed']):
            continue
        mid = classify(name.lower(), vocab)
        if not mid:
            continue
        mech = mechanics[mid]
        mech.remotes.append(path)
        if fact['sites']:
            site = next((x for x in fact['sites'] if x['kind'] in ('F', 'I')), fact['sites'][0])  # a call beats a listener
            what = 'calls' if site['kind'] in ('F', 'I') else 'listens to'
            mech.evidence.append(f"script {site['script'].rsplit('.', 1)[-1]} {what} remote {name}({site['args']})"[:160])
        if fact['observed']:
            mech.evidence.append(f"remote {name} was called {fact['observed'][0]['count']}x while observing the game")
    # calls seen while the game ran become replay candidates when their NAME is an action we understand;
    # spending actions and anything paid or noisy are never replayed
    for rec in records:
        if len(replays) >= 6:
            break
        if rec['t'] != 'Q' or rec['m'] not in ('FireServer', 'InvokeServer') or rec['np']:
            continue
        name = rec['p'].rsplit('.', 1)[-1]
        text = name.lower()
        if _NOISE_REMOTE.search(text) or any(w in text for w in RISKY_WORDS):
            continue
        if any(isinstance(a, str) and any(w in a.lower() for w in RISKY_WORDS) for a in rec['a']):
            continue
        mid = classify(text, vocab)
        if not mid or mid in ('hatch', 'upgrade') or any(r['remote'] == rec['p'] and r['args'] == rec['a'] for r in replays):
            continue
        replays.append({'id': f"replay{len(replays) + 1}", 'label': name, 'mechanic': mid, 'remote': rec['p'],
                        'method': rec['m'], 'args': rec['a'], 'evidence': f"seen {rec['c']}x while observing the game"})
    for mech in mechanics.values():
        n = mech.target_count
        if not n:
            continue
        mech.confidence = min(0.95, 0.35 + 0.08 * min(n, 5) + (0.25 if mech.effects else 0.0) + (0.1 if mech.remotes else 0.0))
        mech.evidence.append(f"{n} target(s) whose label/name matches {mech.label.lower()}")
    currencies: list[str] = []
    for rec in records:
        if rec['t'] == 'V' and '.leaderstats.' in rec['p'] and isinstance(rec['v'], (int, float)) and not isinstance(rec['v'], bool):
            currencies.append(rec['p'].rsplit('.', 1)[-1])
    if not currencies:
        for rec in records:
            if rec['t'] == 'V' and rec['c'] in ('IntValue', 'NumberValue') and CURRENCY_WORDS.search(rec['p'].rsplit('.', 1)[-1]):
                currencies.append(rec['p'].rsplit('.', 1)[-1])
    locations: list[dict] = []
    seen_loc: set[str] = set()
    for rec in records:
        if rec['t'] in 'SZ':
            name = rec.get('n') or rec['p'].rsplit('.', 1)[-1]
            key = f"{name}@{int(rec['x'])},{int(rec['z'])}"
            if key not in seen_loc and len(locations) < 30:
                seen_loc.add(key)
                locations.append({'name': name, 'kind': 'spawn' if rec['t'] == 'S' else 'zone',
                                  'x': rec['x'], 'y': rec['y'], 'z': rec['z']})
    for mid in ('sell', 'upgrade', 'hatch', 'claim'):
        for rec in records:
            if rec['t'] == 'P' and rec['p'] in mechanics[mid].prompts and len(locations) < 30:
                key = f"{mid}@{int(rec['x'])},{int(rec['z'])}"
                if key not in seen_loc:
                    seen_loc.add(key)
                    locations.append({'name': f"{mid}: {rec['a'] or rec['p'].rsplit('.', 1)[-1]}", 'kind': mid,
                                      'x': rec['x'], 'y': rec['y'], 'z': rec['z']})
                    break
    enemies: dict[str, dict] = {}
    for rec in records:
        if rec['t'] == 'N' and rec['m'] > 0:
            name = re.sub(r'[\d_\-\s]+$', '', rec['n']) or rec['n']
            e = enemies.setdefault(name, {'name': name, 'count': 0, 'max_hp': rec['m']})
            e['count'] += 1
    area_records = [r for r in records if r['t'] == 'W']
    area_records.sort(key=lambda r: -r['k'])
    return Analysis(
        place_id=place_id, counts=counts, currencies=sorted(set(currencies))[:8],
        mechanics=[m for m in mechanics.values() if m.target_count],
        locations=locations, enemies=sorted(enemies.values(), key=lambda e: -e['count'])[:6],
        tools=sorted({r['n'] for r in records if r['t'] == 'O'})[:12],
        remotes=counts.get('R', 0), monetized=monetized, replays=replays, probe=probe or {},
        top_areas=[{'name': r['n'], 'class': r['c'], 'objects': r['k']} for r in area_records[:8]],
        complete=complete, remote_facts={k: v for k, v in facts.items() if v['sites'] or v['observed']},
        windows=[{'name': r['p'].rsplit('.', 1)[-1], 'visible': r['vis'], 'texts': r['tx']} for r in records if r['t'] == 'U'][:20],
        seats=counts.get('H', 0), bindables=counts.get('E', 0), scan=dict(scan or {}), memory=dict(memory or {}),
        vocab_updates=vocab_updates)


def decide(analysis: Analysis) -> dict:
    """Choose features ONLY from learned evidence. Returns {features, learned, summary}.

    `learned` is the exact data baked into the delivered script; `features` explains each choice.
    """
    features: list[dict] = []
    groups: list[dict] = []
    for mech in analysis.mechanics:
        targets = {'prompts': mech.prompts, 'clicks': mech.clicks, 'touches': mech.touches, 'buttons': mech.buttons}
        why = mech.evidence + (['observed: ' + '; '.join(mech.effects[:2])] if mech.effects else [])
        groups.append({'id': mech.id, 'label': mech.label, 'spends': mech.spends, 'confidence': round(mech.confidence, 2),
                       'verified': mech.verified, 'effect': scrub(mech.effects[0], 80) if mech.effects else '',
                       'why': '; '.join(why)[:200], 'multi': list(mech.multi), **targets})
        features.append({'feature': f"Auto {mech.label.lower()}", 'mechanic': mech.id, 'confidence': round(mech.confidence, 2),
                         'targets': mech.target_count, 'spends_currency': mech.spends, 'why': why,
                         'verified': mech.verified})
    if analysis.locations:
        features.append({'feature': 'Go to learned locations', 'mechanic': 'travel', 'confidence': 0.9,
                         'targets': len(analysis.locations), 'spends_currency': False,
                         'why': [f"{len(analysis.locations)} spawn/zone/interaction positions observed"]})
    if analysis.enemies:
        features.append({'feature': 'Enemy ESP and auto attack', 'mechanic': 'combat', 'confidence': 0.7,
                         'targets': sum(e['count'] for e in analysis.enemies), 'spends_currency': False,
                         'why': [f"{len(analysis.enemies)} enemy type(s) with health: " + ', '.join(e['name'] for e in analysis.enemies[:3])]})
    for replay in analysis.replays:
        features.append({'feature': f"Replay: {replay['label']}", 'mechanic': replay['mechanic'], 'confidence': 0.6,
                         'targets': 1, 'spends_currency': False, 'why': [replay['evidence'] + f" ({replay['method']} {replay['remote'].rsplit('.', 1)[-1]})"]})
    learned = {
        'currencies': analysis.currencies, 'groups': groups, 'locations': analysis.locations,
        'enemies': [e['name'] for e in analysis.enemies], 'replays': analysis.replays,
        'stats': {'objects': sum(analysis.counts.values()), 'remotes': analysis.remotes,
                  'prompts': analysis.counts.get('P', 0), 'buttons': analysis.counts.get('B', 0),
                  'probed': analysis.probe.get('targets', 0), 'effects': analysis.probe.get('effects', 0),
                  'scriptCalls': ((analysis.scan or {}).get('scripts') or {}).get('calls', 0),
                  'observedCalls': ((analysis.scan or {}).get('observe') or {}).get('calls', 0)},
    }
    summary = [f"learned {sum(analysis.counts.values())} objects: {analysis.remotes} remotes, {analysis.counts.get('P', 0)} prompts, "
               f"{analysis.counts.get('B', 0)} buttons, {analysis.counts.get('N', 0)} enemies"]
    scripts = (analysis.scan or {}).get('scripts') or {}
    if scripts.get('listed') and not scripts.get('read') and not scripts.get('decompile', True):
        summary.append(f"client scripts could not be read (this executor has no decompile); {scripts['listed']} listed")
    elif scripts.get('listed'):
        summary.append(
            f"client scripts: read {scripts.get('read', 0)} of {scripts['listed']}, {scripts.get('calls', 0)} remote call site(s) found, "
            f"{len(analysis.remote_facts)} remote(s) with a known call shape" + (' (stopped early)' if scripts.get('stoppedEarly') else ''))
    elif scripts and not scripts.get('decompile', True):
        summary.append('client scripts could not be read (this executor has no decompile)')
    observe = (analysis.scan or {}).get('observe') or {}
    if observe.get('seconds'):
        summary.append(f"observed {observe.get('calls', 0)} remote call(s) and {observe.get('triggers', 0)} prompt trigger(s) "
                       f"over {observe['seconds']} s" + ('' if observe.get('hook', True) else ' (no hook: only prompt triggers)')
                       + (f"; triggered {observe['swept']} more interaction point(s) by itself"
                          if type(observe.get('swept')) is int and observe['swept'] > 0 else ''))
    blocked = sum(v for v in ((analysis.probe or {}).get('blocked'), observe.get('blocked')) if type(v) is int and v > 0)
    if blocked:
        summary.append(f"blocked {blocked} attempt(s) by a probed control to teleport the player out of the game")
    if analysis.windows:
        summary.append('UI windows read without opening them: ' + ', '.join(
            f"{w['name']}{'' if w['visible'] else ' (closed)'}" for w in analysis.windows[:6]))
    cut = (analysis.scan or {}).get('cut') or {}
    if cut:
        summary.append('kept the most useful records; cut by kind: ' + ', '.join(f"{k} {v}" for k, v in sorted(cut.items())))
    if analysis.memory.get('runs', 0) > 1:
        summary.append(f"earlier runs for this place: {analysis.memory['runs'] - 1}"
                       + (f", {analysis.memory['carried']} observation(s) carried forward" if analysis.memory.get('carried') else ''))
    if analysis.probe:
        summary.append(f"probe: fired {analysis.probe.get('fired', 0)}/{analysis.probe.get('targets', 0)} targets, "
                       f"{analysis.probe.get('effects', 0)} produced a visible effect")
    if analysis.currencies:
        summary.append('currencies: ' + ', '.join(analysis.currencies))
    proven = [m for m in analysis.mechanics if m.verified]
    summary.append(f"{len(proven)} of {len(analysis.mechanics)} mechanics were seen working during the probe; "
                   "the rest are inferred from names only")
    if analysis.probe.get('grouped'):
        summary.append(f"{analysis.probe['grouped']} interaction point path(s) are shared by several identical objects "
                       "(kept as groups; every copy is acted on)")
    if analysis.probe.get('mismatch'):
        summary.append(f"{analysis.probe['mismatch']} object(s) with duplicate or ambiguous paths ignored (they cannot be addressed safely)")
    summary += [f"{f['feature']} ({f['targets']} target(s), confidence {f['confidence']})" for f in features]
    if analysis.monetized:
        summary.append(f"{analysis.monetized} paid/Robux interaction point(s) ignored")
    # Ranked suggestions: never offer a currency-spending feature first, and
    # prefer what the probe actually saw working over name-only inference.
    ranked = sorted(features, key=lambda f: (bool(f.get('spends_currency')),
                                            not bool(f.get('verified')),
                                            -float(f.get('confidence') or 0.0),
                                            -int(f.get('targets') or 0)))
    suggestions = [{'feature': f['feature'], 'mechanic': f.get('mechanic', ''),
                    'confidence': f.get('confidence', 0.0), 'targets': f.get('targets', 0),
                    'spends_currency': bool(f.get('spends_currency')),
                    'verified': bool(f.get('verified')),
                    'evidence': ((f['why'][0] if f.get('why') else 'inferred from names only')[:160])}
                   for f in ranked[:8]]
    return {'features': features, 'learned': learned, 'summary': summary, 'suggestions': suggestions}


# ------------------------------------------------------------------------------------- storage ---

def _digest(payload: dict) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _write_json_atomic(path: Path, payload: dict) -> None:
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.stem}.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=1)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def load_dump(data_dir: str, place_id: int) -> dict | None:
    """The stored dump of an earlier run for this place, or None. Anything that fails its checksum, names a
    different place or holds a record that no longer validates is rejected or dropped, never trusted."""
    path = Path(data_dir) / 'dumps' / f'{int(place_id)}.json'
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get('schema') not in (1, 2) or payload.get('placeId') != int(place_id):
        return None
    claimed = payload.pop('sha256', None)
    if claimed != _digest(payload) or not isinstance(payload.get('records'), list):
        return None
    payload['sha256'] = claimed
    payload['records'] = [r for r in (validate_record(x) for x in payload['records']) if r is not None]
    return payload


def carry_forward(previous: list[dict] | None, records: list[dict]) -> tuple[list[dict], dict]:
    """Bring observations from an earlier run along when what they refer to still exists in this run.

    Probe effects (X) need their target (prompt, click detector or button) to be present again; script call sites
    (Y) and observed calls (Q) need their remote. A new observation of the same thing always wins.
    """
    if not previous:
        return records, {'carried': 0}
    targets = {r['p'] for r in records if r['t'] in 'PCB'}
    remotes = {r['p'] for r in records if r['t'] == 'R'}
    remote_names = {path.rsplit('.', 1)[-1] for path in remotes}
    have_x = {r['p'] for r in records if r['t'] == 'X'}
    have_y = {(r['p'], r['k'], r['n'], r['a']) for r in records if r['t'] == 'Y'}
    have_q = {(r['p'], r['m'], json.dumps(r['a'], sort_keys=True)) for r in records if r['t'] == 'Q'}
    carried: list[dict] = []
    for rec in previous:
        kind = rec['t']
        if kind == 'X' and rec['p'] in targets and rec['p'] not in have_x and (rec['d'] or rec['c']):
            carried.append({**rec, 'carried': True})
        elif kind == 'Y' and not rec['u'] and rec['n'] in remote_names and (rec['p'], rec['k'], rec['n'], rec['a']) not in have_y:
            carried.append({**rec, 'carried': True})
        elif kind == 'Q' and rec['p'] in remotes and (rec['p'], rec['m'], json.dumps(rec['a'], sort_keys=True)) not in have_q:
            carried.append({**rec, 'carried': True})
    return records + carried, {'carried': len(carried)}


def store_dump(data_dir: str, place_id: int, records: list[dict], analysis: Analysis, plan: dict,
               *, scan_id: str, job_id: str, complete: bool) -> Path:
    """Persist the full dump atomically so it can be inspected, diffed and used by the next run."""
    root = Path(data_dir) / 'dumps'
    root.mkdir(parents=True, exist_ok=True)
    path = root / f'{int(place_id)}.json'
    previous = load_dump(data_dir, place_id)
    now = time.time()
    history = list((previous or {}).get('history') or [])[-4:]
    if previous:
        history.append({'capturedAt': previous.get('capturedAt'), 'scanId': previous.get('scanId'),
                        'counts': previous.get('counts'), 'effects': (previous.get('probe') or {}).get('effects')})
    payload = {'schema': 2, 'placeId': int(place_id), 'capturedAt': now, 'scanId': scan_id, 'jobId': job_id,
               'firstCapturedAt': (previous or {}).get('firstCapturedAt') or (previous or {}).get('capturedAt') or now,
               'runs': int((previous or {}).get('runs') or (1 if previous else 0)) + 1,
               'history': history, 'complete': bool(complete), 'counts': analysis.counts, 'probe': analysis.probe,
               'scan': analysis.scan, 'records': records, 'features': plan['features'],
               'scope': 'client-visible metadata and observed effects; mechanics are inferred, not proven'}
    payload['sha256'] = _digest(payload)
    _write_json_atomic(path, payload)
    return path


# The vocabulary: label words that were PROVEN to belong to a mechanic (the probe watched a target with that
# word visibly do something), kept across games so an unfamiliar label in the next game can be understood.
VOCAB_FILE = 'profile_vocab.json'
_VOCAB_LIMIT = 600


def load_vocab(data_dir: str) -> dict:
    try:
        raw = json.loads((Path(data_dir) / VOCAB_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, int]] = {}
    for word, entry in raw.items():
        if not isinstance(word, str) or not re.fullmatch(r'[a-z]{3,20}', word) or not isinstance(entry, dict):
            continue
        counts = {k: v for k, v in entry.items() if k in _MECH_IDS and type(v) is int and 0 < v < 1_000_000}
        if counts:
            out[word] = counts
    return out


def update_vocab(data_dir: str, updates: dict[str, str]) -> dict:
    """Merge proven words into the stored vocabulary (atomic) and return it."""
    vocab = load_vocab(data_dir)
    for word, mid in updates.items():
        if mid in _MECH_IDS and re.fullmatch(r'[a-z]{3,20}', word) and word not in _STOPWORDS:
            entry = vocab.setdefault(word, {})
            entry[mid] = entry.get(mid, 0) + 1
    if len(vocab) > _VOCAB_LIMIT:
        ranked = sorted(vocab.items(), key=lambda kv: -sum(kv[1].values()))[:_VOCAB_LIMIT]
        vocab = dict(ranked)
    if updates:
        root = Path(data_dir)
        root.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(root / VOCAB_FILE, vocab)
    return vocab
