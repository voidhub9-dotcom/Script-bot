"""Conservative, bounded lobby-to-gameplay navigation.

The client uses ordinary Humanoid:MoveTo to approach a clear PLAY / JOIN pad.
No remote calls, fabricated teleport IDs, or purchases. Client CFrame
repositioning exists only behind an explicit opt-in; it is off by default.
The server decides whether the pad queues or teleports the player.
"""
from __future__ import annotations
import re

# One-line, short marker responses avoid the bridge's 500-byte value limit.
STATUS_MARKER = 'SB_QUEUE_STATUS:'
START_MARKER = 'SB_QUEUE_START:'
PROBE_MARKER = 'SB_QUEUE_PROBE:'

# Verify that the tool runs Luau and retains state across calls before moving a character.
# Probe nonce is a fixed marker scoped to this short-lived queue attempt, not a secret.
PROBE_WRITE_LUA = r"""
local g = getgenv and getgenv()
if type(g) ~= 'table' then return 'SB_QUEUE_PROBE:no-getgenv' end
g.SBQueueProbe = {place=game.PlaceId, token='queue-v2'}
return 'SB_QUEUE_PROBE:written'
"""
PROBE_READ_LUA = r"""
local g = getgenv and getgenv()
local p = type(g)=='table' and g.SBQueueProbe
if type(p)~='table' then return 'SB_QUEUE_PROBE:not-visible' end
if p.place~=game.PlaceId or p.token~='queue-v2' then return 'SB_QUEUE_PROBE:wrong-session' end
g.SBQueueProbe=nil
return 'SB_QUEUE_PROBE:ready'
"""

QUEUE_CANDIDATES_MARKER = 'SB_QUEUE_CANDIDATES:'
QUEUE_CANDIDATES_LUA = r'''local Players=game:GetService('Players')
local player=Players.LocalPlayer
local char=player and player.Character
local root=char and char:FindFirstChild('HumanoidRootPart')
if not root then return 'SB_QUEUE_CANDIDATES:no-character' end
local candidates = {}
local signs = {}
local scanned = 0
local began = os.clock()
local function norm(t) return string.lower(tostring(t or '')) end
local function prohibited(t)
 t = norm(t)
 return string.find(t,'reserved',1,true) or string.find(t,'private',1,true)
  or string.find(t,'shop',1,true) or string.find(t,'purchase',1,true)
  or string.find(t,'vip',1,true) or string.find(t,'friends only',1,true)
end
local function play(t)
 t=norm(t)
 return string.find(t,'play',1,true) or string.find(t,'start',1,true)
end
local function queued(t)
 t=norm(t)
 return string.find(t,'queue',1,true) or string.find(t,'join',1,true)
end
-- "STEP ON ..." is the explicit activation instruction on a floor pad. Treat it
-- as the strongest sign that a surface is a public queue pad, stronger than a
-- bare PLAY label or a JOIN-only sign, so lobby decor and shop/pay pads lose.
local function stepOn(t)
 t=norm(t)
 return string.find(t,'step on',1,true) or string.find(t,'stand on',1,true)
  or string.find(t,'step here',1,true) or string.find(t,'walk on',1,true)
end
-- A sign may live in a different model than its floor pad. Gather world-space
-- sign hints once; never assume every nearby "join" sign is a public pad.
local objects = workspace:GetDescendants()
for _,o in ipairs(objects) do
 scanned=scanned+1
 if scanned>6500 or os.clock()-began>0.35 then break end
 if o:IsA('TextLabel') or o:IsA('TextButton') then
  local t=norm(o.Text)
  if play(t) or queued(t) or stepOn(t) or prohibited(t) then
   local gui=o:FindFirstAncestorWhichIsA('BillboardGui') or o:FindFirstAncestorWhichIsA('SurfaceGui')
   local adornee=gui and gui.Adornee
   local anchor=adornee and adornee:IsA('BasePart') and adornee
   if not anchor then anchor=o:FindFirstAncestorWhichIsA('BasePart') end
   if anchor then signs[#signs+1]={pos=anchor.Position,text=t} end
  end
 end
end
local function score(part)
 if not part:IsA('BasePart') then return nil end
 -- Queue pad must be a reasonably broad, horizontal floor surface.
 if part.Size.X<2.5 or part.Size.Z<2.5 or part.Size.Y>9 then return nil end
 local p=part.Parent
 local nm=norm(part.Name..' '..(p and p.Name or ''))
 if prohibited(nm) then return nil end
 local dist=(root.Position-part.Position).Magnitude
 if dist>100 then return nil end
 local s=0
 if play(part.Name) then s=s+12 elseif queued(part.Name) then s=s+8 end
 if p then
  if play(p.Name) then s=s+8 elseif queued(p.Name) then s=s+5 end
 end
 -- Signs above or adjacent to a pad are more reliable than arbitrary names.
 -- Reject pads with reserved / VIP signage, even when they also say PLAY.
 local signPlay, signJoin, signStep = false,false,false
 for _,sign in ipairs(signs) do
  local horizontal=(Vector3.new(sign.pos.X,0,sign.pos.Z)-Vector3.new(part.Position.X,0,part.Position.Z)).Magnitude
  local vertical=sign.pos.Y-part.Position.Y
  if horizontal<math.max(7,math.min(11,part.Size.X/2+5)) and vertical>-2 and vertical<18 then
   if prohibited(sign.text) then return nil end
   if play(sign.text) then signPlay=true end
   if queued(sign.text) then signJoin=true end
   -- A STEP ON sign also satisfies the public-PLAY requirement for a surface
   -- that cannot be touched, and outranks every other hint when ranking pads.
   if stepOn(sign.text) then signStep=true; signPlay=true end
  end
 end
 -- CanTouch=False does not rule out position-based or scripted queue entry.
 -- But such a surface requires an explicit, nearby, public PLAY sign;
 -- a generic model name, collision, or JOIN-only sign is not enough.
 if not part.CanTouch and not signPlay then return nil end
 if signStep then s=s+20 elseif signPlay then s=s+14 elseif signJoin then s=s+5 end
 if part.CanTouch then s=s+6 end
 if s<8 then return nil end
 if part:IsA('SpawnLocation') then s=s+1 end
 -- Prefer visible public PLAY pads. Among equally valid pads, use nearest
 -- distance rather than failing with ambiguous-pads on symmetric lobbies.
 return s,dist
end
for _,o in ipairs(objects) do
 if os.clock()-began>0.45 then break end
 if o:IsA('BasePart') then
  local rating,dist=score(o)
  if rating then candidates[#candidates+1]={part=o,score=rating,dist=dist} end
 end
end
table.sort(candidates,function(a,b)
 if a.score~=b.score then return a.score>b.score end
 if math.abs(a.dist-b.dist)>0.01 then return a.dist<b.dist end
 return a.part:GetFullName()<b.part:GetFullName()
end)

if #candidates==0 then return 'SB_QUEUE_CANDIDATES:no-public-play-surface' end
local out={}
for i=1,math.min(5,#candidates) do
 local c=candidates[i]
 local label=c.part:GetFullName():gsub('[\r\n|]',' ')
 if #label>84 then label=label:sub(-84) end
 out[#out+1]=string.format('%d~%s~%d~%d',i,label,c.score,math.floor(c.dist+0.5))
end
return 'SB_QUEUE_CANDIDATES:'..table.concat(out,'|')
'''

QUEUE_LUA = r'''
local g = getgenv()
local Players = game:GetService('Players')
local player = Players.LocalPlayer
local char = player and player.Character
local root = char and char:FindFirstChild('HumanoidRootPart')
local hum = char and char:FindFirstChildOfClass('Humanoid')
if not root or not hum or hum.Health <= 0 then return 'SB_QUEUE_START:no-character' end
local current = g.SBQueueV1
if type(current)=='table' and current.place == game.PlaceId and current.started and os.clock()-current.started<135 then
 return 'SB_QUEUE_START:already-running'
end
local candidates = {}
local signs = {}
local scanned = 0
local began = os.clock()
local function norm(t) return string.lower(tostring(t or '')) end
local function prohibited(t)
 t = norm(t)
 return string.find(t,'reserved',1,true) or string.find(t,'private',1,true)
  or string.find(t,'shop',1,true) or string.find(t,'purchase',1,true)
  or string.find(t,'vip',1,true) or string.find(t,'friends only',1,true)
end
local function play(t)
 t=norm(t)
 return string.find(t,'play',1,true) or string.find(t,'start',1,true)
end
local function queued(t)
 t=norm(t)
 return string.find(t,'queue',1,true) or string.find(t,'join',1,true)
end
-- "STEP ON ..." is the explicit activation instruction on a floor pad. Treat it
-- as the strongest sign that a surface is a public queue pad, stronger than a
-- bare PLAY label or a JOIN-only sign, so lobby decor and shop/pay pads lose.
local function stepOn(t)
 t=norm(t)
 return string.find(t,'step on',1,true) or string.find(t,'stand on',1,true)
  or string.find(t,'step here',1,true) or string.find(t,'walk on',1,true)
end
-- A sign may live in a different model than its floor pad. Gather world-space
-- sign hints once; never assume every nearby "join" sign is a public pad.
local objects = workspace:GetDescendants()
for _,o in ipairs(objects) do
 scanned=scanned+1
 if scanned>6500 or os.clock()-began>0.35 then break end
 if o:IsA('TextLabel') or o:IsA('TextButton') then
  local t=norm(o.Text)
  if play(t) or queued(t) or stepOn(t) or prohibited(t) then
   local gui=o:FindFirstAncestorWhichIsA('BillboardGui') or o:FindFirstAncestorWhichIsA('SurfaceGui')
   local adornee=gui and gui.Adornee
   local anchor=adornee and adornee:IsA('BasePart') and adornee
   if not anchor then anchor=o:FindFirstAncestorWhichIsA('BasePart') end
   if anchor then signs[#signs+1]={pos=anchor.Position,text=t} end
  end
 end
end
local function score(part)
 if not part:IsA('BasePart') then return nil end
 -- Queue pad must be a reasonably broad, horizontal floor surface.
 if part.Size.X<2.5 or part.Size.Z<2.5 or part.Size.Y>9 then return nil end
 local p=part.Parent
 local nm=norm(part.Name..' '..(p and p.Name or ''))
 if prohibited(nm) then return nil end
 local dist=(root.Position-part.Position).Magnitude
 if dist>100 then return nil end
 local s=0
 if play(part.Name) then s=s+12 elseif queued(part.Name) then s=s+8 end
 if p then
  if play(p.Name) then s=s+8 elseif queued(p.Name) then s=s+5 end
 end
 -- Signs above or adjacent to a pad are more reliable than arbitrary names.
 -- Reject pads with reserved / VIP signage, even when they also say PLAY.
 local signPlay, signJoin, signStep = false,false,false
 for _,sign in ipairs(signs) do
  local horizontal=(Vector3.new(sign.pos.X,0,sign.pos.Z)-Vector3.new(part.Position.X,0,part.Position.Z)).Magnitude
  local vertical=sign.pos.Y-part.Position.Y
  if horizontal<math.max(7,math.min(11,part.Size.X/2+5)) and vertical>-2 and vertical<18 then
   if prohibited(sign.text) then return nil end
   if play(sign.text) then signPlay=true end
   if queued(sign.text) then signJoin=true end
   -- A STEP ON sign also satisfies the public-PLAY requirement for a surface
   -- that cannot be touched, and outranks every other hint when ranking pads.
   if stepOn(sign.text) then signStep=true; signPlay=true end
  end
 end
 -- CanTouch=False does not rule out position-based or scripted queue entry.
 -- But such a surface requires an explicit, nearby, public PLAY sign;
 -- a generic model name, collision, or JOIN-only sign is not enough.
 if not part.CanTouch and not signPlay then return nil end
 if signStep then s=s+20 elseif signPlay then s=s+14 elseif signJoin then s=s+5 end
 if part.CanTouch then s=s+6 end
 if s<8 then return nil end
 if part:IsA('SpawnLocation') then s=s+1 end
 -- Prefer visible public PLAY pads. Among equally valid pads, use nearest
 -- distance rather than failing with ambiguous-pads on symmetric lobbies.
 return s,dist
end
for _,o in ipairs(objects) do
 if os.clock()-began>0.45 then break end
 if o:IsA('BasePart') then
  local rating,dist=score(o)
  if rating then candidates[#candidates+1]={part=o,score=rating,dist=dist} end
 end
end
table.sort(candidates,function(a,b)
 if a.score~=b.score then return a.score>b.score end
 if math.abs(a.dist-b.dist)>0.01 then return a.dist<b.dist end
 return a.part:GetFullName()<b.part:GetFullName()
end)
if #candidates==0 then return 'SB_QUEUE_START:no-public-play-surface' end
-- Qwen may choose only an index from this same bounded live candidate list.
local pref=tonumber(g.SBQueuePreferredIndex)
g.SBQueuePreferredIndex=nil
local allowLocalSnap=(g.SBQueueAllowLocalSnap==true)
g.SBQueueAllowLocalSnap=nil
if pref and pref>=1 and pref<=math.min(5,#candidates) and pref==math.floor(pref) then
 local chosen=table.remove(candidates,pref)
 table.insert(candidates,1,chosen)
end
-- A selection dialog may appear after touching a pad. Only inspect the
-- player's *visible* GUI; refuse purchase/paid/private options. We don't
-- treat a successful click as a successful queue or teleport.
local function visible(button)
 -- The lobby's click targets are transparent "Hit" buttons that are not
 -- Active, so visibility is the only reliable gate here; size filters slivers.
 if not button:IsA('GuiButton') or not button.Visible then return false end
 local node=button.Parent
 while node and not node:IsA('ScreenGui') do
  if node:IsA('GuiObject') and not node.Visible then return false end
  node=node.Parent
 end
 if not node or not node.Enabled then return false end
 local sz=button.AbsoluteSize
 return sz.X>=18 and sz.Y>=12
end
-- Read labels on child TextLabels and text-like button descendants. Many
-- Roblox mobile menus use ImageButtons with the visible text in children.
local function buttonWords(o)
 local parts={o.Name}
 if o:IsA('TextButton') then parts[#parts+1]=o.Text end
 local count=0
 for _,child in ipairs(o:GetDescendants()) do
  count=count+1
  if count>24 then break end
  if (child:IsA('TextLabel') or child:IsA('TextButton')) and child.Visible then
   parts[#parts+1]=child.Text
  end
 end
 return norm(table.concat(parts,' '))
end
-- This build draws its labels as TextLabels and places unnamed/"Hit" TextButtons
-- over them, so a button's own Text is empty. Pair each button with the visible
-- label it covers; those labels carry the meaning (SOLO, SLOT 1, CREATE).
local function visibleLabels(pg)
 local list={}
 local scanned=0
 for _,o in ipairs(pg:GetDescendants()) do
  scanned=scanned+1
  if scanned>2000 then break end
  if o:IsA('TextLabel') and o.Visible and #tostring(o.Text)>0 then
   local node=o
   local ok=true
   while node and not node:IsA('ScreenGui') do
    if node:IsA('GuiObject') and not node.Visible then ok=false break end
    node=node.Parent
   end
   if ok and node and node.Enabled then
    list[#list+1]={text=tostring(o.Text),pos=o.AbsolutePosition,size=o.AbsoluteSize}
   end
  end
 end
 return list
end
local function coveredLabel(button,labels)
 local center=button.AbsolutePosition+button.AbsoluteSize/2
 local best,bestDist=nil,math.huge
 for _,l in ipairs(labels) do
  local gap=((l.pos+l.size/2)-center).Magnitude
  if gap<bestDist then best,bestDist=l,gap end
 end
 return best,bestDist
end
local function moonDialogOpen(pg)
 local start,moon=false,false
 local scanned=0
 for _,o in ipairs(pg:GetDescendants()) do
  scanned=scanned+1
  if scanned>1200 then break end
  if o:IsA('TextLabel') and o.Visible then
   local t=norm(o.Text)
   local root=o:FindFirstAncestorWhichIsA('ScreenGui')
   if root and root.Enabled then
    if string.find(t,'start a moon',1,true) then start=true end
    if string.find(t,'your moon',1,true) then moon=true end
   end
  end
 end
 return start and moon
end
-- Generic, client-evidence-only matchmaking state machine. Read the actual
-- visible dialog every time; never assume a previous click took effect.
local function contains(t,word) return string.find(t,word,1,true)~=nil end
local function risky(t)
 for _,word in ipairs({'robux','purchase','buy','paid','premium','vip','private','invite only','delete','overwrite','reset','erase','wipe','replace','skip','leave','cancel','back','close'}) do
  if contains(t,word) then return true end
 end
 return false
end
local function dialogContext(pg)
 local words={}
 local scanned=0
 for _,o in ipairs(pg:GetDescendants()) do
  scanned=scanned+1
  if scanned>1400 then break end
  if (o:IsA('TextLabel') or o:IsA('TextButton')) and o.Visible then
   local root=o:FindFirstAncestorWhichIsA('ScreenGui')
   if root and root.Enabled then words[#words+1]=norm(o.Text) end
  end
 end
 local text=table.concat(words,' ')
 -- A meaningful public matchmaking cue is required. A generic shop or UI
 -- button elsewhere in the HUD must never count as a queue option.
 local hasQueueCue=contains(text,'how many in your party') or contains(text,'start a moon')
  or contains(text,'matchmaking') or contains(text,'choose a map') or contains(text,'select a map')
  or contains(text,'choose difficulty') or contains(text,'select difficulty')
  or contains(text,'party size') or contains(text,'create lobby')
  or contains(text,'select a slot') or contains(text,'your moon')
  or contains(text,'waiting for players') or contains(text,'ready up')
 return hasQueueCue,text
end
local function optionKind(words,context)
 if contains(words,'solo') or contains(words,'1 player') or contains(words,'1/1')
  or string.match(words,'^%s*1%s*$') then return 'party',100 end
 if contains(words,'duo') or contains(words,'trio') or contains(words,'squad') then return 'party',30 end
 if contains(words,'slot') or contains(words,'save') or contains(words,'clean') then return 'slot',40 end
 if contains(words,'easy') or contains(words,'normal') or contains(words,'hard') then
  return 'difficulty',contains(words,'normal') and 95 or 45
 end
 if contains(words,'map') or contains(context,'mapvote') or contains(context,'mapselect') then return 'map',50 end
 if contains(words,'create') or contains(words,'ready') or contains(words,'start') or contains(words,'launch') or contains(words,'join') or contains(words,'confirm') then return 'confirm',75 end
 return nil,0
end
local function selectionOptions()
 local pg=player:FindFirstChildOfClass('PlayerGui')
 if not pg then return {} end
 local cue,dialogText=dialogContext(pg)
 if not cue then return {} end
 local options={}
 local labels=visibleLabels(pg)
 local moonDialog=moonDialogOpen(pg)
 local scanned=0
 for _,o in ipairs(pg:GetDescendants()) do
  scanned=scanned+1
  if scanned>1500 then break end
  if o:IsA('GuiButton') and visible(o) then
   local covered,coveredGap=coveredLabel(o,labels)
   local words=buttonWords(o)
   -- A "Hit" button carries no text of its own, so it inherits the meaning of
   -- the label it covers (SOLO, SLOT 1, CREATE).
   if covered and coveredGap<=60 then words=words..' '..norm(covered.text) end
   local parent=o.Parent
   local context=norm((parent and parent.Name or '')..' '..(parent and parent.Parent and parent.Parent.Name or ''))
   local full=words..' '..context
   if not risky(full) and not prohibited(full) then
    local kind,score=optionKind(words,context)
    if kind then
     -- Slot choices must explicitly be fresh/empty/new. A selected/highlighted
     -- slot alone does not prove it is safe to overwrite existing progress.
     if kind~='slot' or contains(full,'empty') or contains(full,'new') or contains(full,'unused')
       or (moonDialog and contains(dialogText,'no saved moon yet')) then
      options[#options+1]={button=o,score=score,kind=kind,label=words}
     end
    end
   end
  end
 end
 table.sort(options,function(x,y)
  if x.score~=y.score then return x.score>y.score end
  return x.button:GetFullName()<y.button:GetFullName()
 end)
 return options
end
local state={place=game.PlaceId,started=os.clock(),status='moving',target='',attempts=0,selectionAttempts=0,arrivals=0,uiCandidates=0,lastDistance=-1,uiList=nil,selectionChoice=nil,queueStage=1,snaps=0,attemptLog={},lostPad=0,pathFailures=0,replans=0,stalls=0,lastClickPath='',lastClickAt=0,stageHistory={}}
g.SBQueueV1=state
local function chooseSelection()
 local options=selectionOptions()
 if #options==0 then return 'none' end
 state.uiList=options
 -- Re-scan on every step and prioritize configured choices over confirmations.
 -- When a category is absent, it is simply not a required step for this game.
 local buckets={party={},slot={},difficulty={},map={},confirm={}}
 for _,opt in ipairs(options) do buckets[opt.kind][#buckets[opt.kind]+1]=opt end
 local phase=nil
 for _,kind in ipairs({'party','slot','difficulty','map','confirm'}) do
  if #buckets[kind]>0 and not state.stageHistory[kind] then phase=kind break end
 end
 if not phase then return 'selection-awaiting' end
 local group=buckets[phase]
 local selectedIndex=tonumber(state.selectionChoice)
 local top=nil
 if selectedIndex and selectedIndex==math.floor(selectedIndex) and selectedIndex>=1 and selectedIndex<=math.min(6,#options) then
  local selected=options[selectedIndex]
  if selected.kind==phase then top=selected end
  state.selectionChoice=nil
 end
 if not top then
  if phase=='party' then
   local solos={}
   for _,o in ipairs(group) do if contains(o.label,'solo') or contains(o.label,'1 player') or contains(o.label,'1/1') then solos[#solos+1]=o end end
   if #solos==1 then top=solos[1] end
  elseif phase=='difficulty' then
   local normals={}
   for _,o in ipairs(group) do if contains(o.label,'normal') then normals[#normals+1]=o end end
   if #normals==1 then top=normals[1] end
  elseif phase=='slot' then
   -- Prefer the first explicitly fresh slot; never infer that an existing save is disposable.
   local first={}
   for _,o in ipairs(group) do if contains(o.label,'slot 1') or contains(o.label,'slot1') then first[#first+1]=o end end
   if #first==1 then top=first[1] elseif #group==1 then top=group[1] end
  elseif phase=='map' then
   if #group==1 then top=group[1] end
  elseif phase=='confirm' and #group==1 then
   top=group[1]
  end
 end
 if not top then return 'selection-awaiting' end
 -- Do not repeatedly click a sticky button if the UI has not progressed.
 local path=top.button:GetFullName()
 if state.lastClickPath==path and os.clock()-state.lastClickAt<7 then return 'selection-pending' end
 if state.selectionAttempts>=7 then return 'selection-limit' end
 -- VirtualInputManager mouse events are ignored by this game's GUI (verified: its
 -- own shop Close button did not react to one), while a VirtualUser touch tap
 -- does land. Tap, never synthesize a mouse press.
 local button=top.button
 local center=button.AbsolutePosition+button.AbsoluteSize/2
 local success=false
 -- Verified against this game: its GUI ignores synthetic VirtualInputManager
 -- mouse presses (the shop's own Close button did not react to one) but does
 -- accept a VirtualUser touch tap, so tap first and keep the mouse path only as
 -- a fallback for clients where VirtualUser is unavailable.
 local ok,vu=pcall(function() return game:GetService('VirtualUser') end)
 if ok and vu and type(vu.ClickButton1)=='function' then
  success=pcall(function()
   pcall(function() vu:CaptureController() end)
   vu:ClickButton1(Vector2.new(math.floor(center.X),math.floor(center.Y)))
  end)
 end
 if not success then
  local okVim,vim=pcall(function() return game:GetService('VirtualInputManager') end)
  if okVim and vim and type(vim.SendMouseButtonEvent)=='function' then
   success=pcall(function()
    vim:SendMouseButtonEvent(center.X,center.Y,0,true,game,0)
    vim:SendMouseButtonEvent(center.X,center.Y,0,false,game,0)
   end)
  end
 end
 if not success then return 'selection-unsupported' end
 state.selectionAttempts=state.selectionAttempts+1
 state.stageHistory[phase]=true
 state.lastClickPath=path
 state.lastClickAt=os.clock()
 -- Preserve legacy Moon-stage telemetry without hardcoding Moon-only flow.
 if moonDialogOpen(player:FindFirstChildOfClass('PlayerGui')) then
  state.queueStage=math.min(4,(state.queueStage or 1)+1)
 end
 return 'selection-attempted'
end
-- Only activate an observed, nearby public queue prompt. Never guess remote calls.
local function tryNearbyQueuePrompt(pad)
 local found={}
 local character=player.Character
 local currentRoot=character and character:FindFirstChild('HumanoidRootPart')
 if not currentRoot then return 'prompt-no-character' end
 local scanned=0
 for _,o in ipairs(workspace:GetDescendants()) do
  scanned=scanned+1
  if scanned>6500 then break end
  if o:IsA('ProximityPrompt') and o.Enabled then
   local anchor=o.Parent
   if anchor and anchor:IsA('Attachment') then anchor=anchor.Parent end
   if anchor and anchor:IsA('BasePart') then
    local label=norm(o.Name..' '..o.ActionText..' '..o.ObjectText..' '..anchor.Name)
    if not prohibited(label) and (play(label) or queued(label)) then
     local proximity=(currentRoot.Position-anchor.Position).Magnitude
     local padDist=(pad.Position-anchor.Position).Magnitude
     if proximity<=math.min(12,math.max(4,o.MaxActivationDistance+1)) and padDist<17 then
      found[#found+1]=o
     end
    end
   end
  end
 end
 if #found==0 then return 'prompt-not-found' end
 if #found>1 then return 'prompt-ambiguous' end
 local prompt=found[1]
 local started=pcall(function() prompt:InputHoldBegin() end)
 if not started then return 'prompt-unsupported' end
 task.wait(math.min(2,math.max(0.1,prompt.HoldDuration)))
 pcall(function() prompt:InputHoldEnd() end)
 state.selectionAttempts=state.selectionAttempts+1
 return 'prompt-attempted'
end
-- Walk through no more than three high-confidence public pads, giving each
-- a real wait for matchmaking. Never repeatedly click paid or unknown UI.
task.spawn(function()
 local deadline=os.clock()+125
 local limit=math.min(#candidates,3)
 for i=1,limit do
  if g.SBQueueV1~=state or game.PlaceId~=state.place or os.clock()>deadline then break end
  local pad=candidates[i].part
  state.target=pad.Name
  state.targetPart=pad
  state.targetCanTouch=pad.CanTouch
  state.attempts=i
  state.lastDistance=-1
  state.offPadSamples=0
  state.insideFootprint=false
  state.validStandingHeight=false
  state.status='moving'
  local attempt={name=pad.Name,reached=false,lastDistance=-1,lost=false,selection=false}
  state.attemptLog[i]=attempt
  -- The pad may be rotated. Evaluate geometry in its own CFrame, not
  -- by horizontal distance to its center in world coordinates.
  local function padFootprint(worldPosition)
   local localPos=pad.CFrame:PointToObjectSpace(worldPosition)
   local halfX=pad.Size.X/2
   local halfZ=pad.Size.Z/2
   local top=pad.Size.Y/2
   local within=math.abs(localPos.X)<=halfX+0.25 and math.abs(localPos.Z)<=halfZ+0.25
   local standing=localPos.Y>=top+0.3 and localPos.Y<=top+8
   local edgeGap=math.sqrt(math.max(0,math.abs(localPos.X)-halfX)^2+math.max(0,math.abs(localPos.Z)-halfZ)^2)
   return within and standing,within,standing,edgeGap,localPos
  end
  -- HumanoidRootPart target is above the pad's top face in pad-local space.
  local dest=pad.CFrame:PointToWorldSpace(Vector3.new(0,pad.Size.Y/2+2.8,0))
  -- Optional local relocation to a *client-observed* public queue pad.
  -- This moves the avatar locally, not between Roblox PlaceIds. The server
  -- may correct the position or decline to queue the player.
  if allowLocalSnap and i==1 and root and root.Parent and (root.Position-pad.Position).Magnitude<=100 then
   local ok=pcall(function()
    root.CFrame=CFrame.new(dest)
   end)
   if ok then state.snaps=state.snaps+1 end
  end
  -- Pathfinding, rather than retrying a straight line into lobby walls.
  -- Cap each ComputeAsync and fall back to plain MoveTo if the navigation
  -- mesh has no path. Never treat path completion as queue activation.
  local pathService=game:GetService('PathfindingService')
  local waypoints={}
  local waypointIndex=1
  local replans=0
  local lastProgress=os.clock()
  local bestDistance=math.huge
  local function plan(from)
   local ok,path=pcall(function()
    local candidate=pathService:CreatePath({AgentRadius=2,AgentHeight=5,AgentCanJump=true,WaypointSpacing=4})
    candidate:ComputeAsync(from,dest)
    return candidate
   end)
   waypoints={}
   waypointIndex=1
   if ok and path and path.Status==Enum.PathStatus.Success then
    for _,w in ipairs(path:GetWaypoints()) do
     waypoints[#waypoints+1]=w
    end
   else
    state.pathFailures=state.pathFailures+1
   end
  end
  local startRoot=player.Character and player.Character:FindFirstChild('HumanoidRootPart')
  plan(startRoot and startRoot.Position or pad.Position)
  local approachUntil=math.min(deadline,os.clock()+27)
  local arrived=false
  local footprintSince=nil
  while g.SBQueueV1==state and game.PlaceId==state.place and os.clock()<approachUntil do
   local c=player.Character
   local h=c and c:FindFirstChildOfClass('Humanoid')
   local r=c and c:FindFirstChild('HumanoidRootPart')
   if not h or not r or h.Health<=0 then state.status='character-lost'; return end
   local delta=r.Position-pad.Position
   local horizontal=Vector3.new(delta.X,0,delta.Z).Magnitude
   state.lastDistance=math.floor(horizontal+0.5)
   attempt.lastDistance=state.lastDistance
   local overPad,insideXZ,validHeight,edgeGap=padFootprint(r.Position)
   state.lastEdgeGap=math.floor(edgeGap*10+0.5)/10
   state.insideFootprint=insideXZ
   state.validStandingHeight=validHeight
   if overPad then
    if not footprintSince then footprintSince=os.clock() end
    -- A brief stable residence prevents a single near-center reading
    -- from being misreported as an actual pad arrival.
    h:MoveTo(dest)
    if os.clock()-footprintSince>=0.9 then
     arrived=true
     state.arrivals=state.arrivals+1
     attempt.reached=true
     state.status='on-pad'
     break
    end
    task.wait(0.25)
   else
    footprintSince=nil
   end
   if overPad then continue end
   if delta.Magnitude>140 then state.status='out-of-range'; return end
   -- Track genuine progress. A stuck character triggers a bounded replan;
   -- otherwise repeatedly calling MoveTo(dest) does not solve obstacles.
   if horizontal<bestDistance-1.5 then
    bestDistance=horizontal
    lastProgress=os.clock()
   elseif os.clock()-lastProgress>5 and replans<2 then
    replans=replans+1
    state.replans=state.replans+1
    plan(r.Position)
    lastProgress=os.clock()
   elseif os.clock()-lastProgress>7 then
    state.stalls=state.stalls+1
    state.status='navigation-stalled'
    break
   end
   local goal=dest
   if waypointIndex<=#waypoints then
    local wp=waypoints[waypointIndex]
    if (r.Position-wp.Position).Magnitude<4 then
     waypointIndex=waypointIndex+1
     wp=waypoints[waypointIndex]
    end
    if wp then
     goal=wp.Position
     if wp.Action==Enum.PathWaypointAction.Jump then h.Jump=true end
    end
   end
   h:MoveTo(goal)
   task.wait(1.1)
  end
  if arrived then
   -- The pad panel needs a party size, a slot and CREATE; one tap per ~7 s
   -- (see lastClickAt) means this window has to cover the whole sequence.
   local waitUntil=math.min(deadline,os.clock()+70)
   local attempted=false
   local promptChecked=false
   while g.SBQueueV1==state and game.PlaceId==state.place and os.clock()<waitUntil do
    local current=player.Character
    local currentRoot=current and current:FindFirstChild('HumanoidRootPart')
    local currentHum=current and current:FindFirstChildOfClass('Humanoid')
    if not currentRoot or not currentHum or currentHum.Health<=0 then state.status='character-lost'; return end
    local drift=currentRoot.Position-pad.Position
    local horizontal=Vector3.new(drift.X,0,drift.Z).Magnitude
    state.lastDistance=math.floor(horizontal+0.5)
    attempt.lastDistance=state.lastDistance
    local onPad,withinXZ,standingHeight,edgeGap=padFootprint(currentRoot.Position)
    state.insideFootprint=withinXZ
    state.validStandingHeight=standingHeight
    state.lastEdgeGap=math.floor(edgeGap*10+0.5)/10
    if not onPad then
     state.offPadSamples=(state.offPadSamples or 0)+1
     -- A small amount of drift is normal during pathfinding; recenter
     -- using ordinary movement, but never treat recentering as queue activation.
     if state.offPadSamples<=2 and edgeGap<=4 then
      currentHum:MoveTo(dest)
      task.wait(1)
      continue
     else
      attempt.lost=true
      state.lostPad=state.lostPad+1
      state.status='left-pad'
      break
     end
    else
     state.offPadSamples=0
    end
    local options=selectionOptions()
    state.uiCandidates=math.max(state.uiCandidates,#options)
    if #options>0 then
     if state.selectionAttempts<7 then
      local result=chooseSelection()
      state.status=result
      if result=='selection-ambiguous' or result=='selection-unsupported' or result=='selection-limit' then return end
      attempted=(result=='selection-attempted')
      attempt.selection=attempted
     end
    elseif not attempted then
     state.status='queue-waiting'; state.uiList=nil
     if not promptChecked then
      promptChecked=true
      local outcome=tryNearbyQueuePrompt(pad)
      if outcome=='prompt-attempted' then
       attempted=true
       attempt.selection=true
       state.status=outcome
      elseif outcome=='prompt-ambiguous' then
       state.status=outcome
       return
      end
     end
    end
    task.wait(2)
   end
  end
  -- A reached pad is useful evidence. Do not abandon it for unrelated,
  -- possibly unreachable pads when the unresolved problem is activation.
  if arrived and g.SBQueueV1==state and game.PlaceId==state.place and not attempt.lost then
   state.status='activation-unconfirmed'
   return
  end
  if g.SBQueueV1==state then state.status='queue-retry' end
 end
 if g.SBQueueV1==state and game.PlaceId==state.place then state.status='timeout' end
end)
return 'SB_QUEUE_START:moving'
'''

# Read-only survey of the *exact selected pad*, not arbitrary lobby objects.
# Extract only bounded metadata; the bridge can truncate large return values.
ACTIVATION_MARKER = 'SB_QUEUE_ACTIVATION:'
ACTIVATION_LUA = r'''local s=getgenv().SBQueueV1
if type(s)~='table' or s.place~=game.PlaceId then return 'SB_QUEUE_ACTIVATION:no-session' end
local pad=s.targetPart
if not pad or not pad:IsA('BasePart') or not pad:IsDescendantOf(workspace) then return 'SB_QUEUE_ACTIVATION:no-pad' end
local function norm(t) return tostring(t or ''):lower() end
local function clean(t)
 t=tostring(t or ''):gsub('[^%w%s_%-]',' '):gsub('%s+',' '):sub(1,28)
 return t
end
local prompts,clicks,touches,worldGuis,labels=0,0,0,0,{}
local root=pad
for i=1,2 do if root.Parent and root.Parent~=workspace then root=root.Parent end end
local n=0
for _,o in ipairs(root:GetDescendants()) do
 n=n+1
 if n>500 then break end
 if o:IsA('ProximityPrompt') then prompts=prompts+1 end
 if o:IsA('ClickDetector') then clicks=clicks+1 end
 if o:IsA('TouchTransmitter') then touches=touches+1 end
 if o:IsA('BillboardGui') or o:IsA('SurfaceGui') then worldGuis=worldGuis+1 end
 if (o:IsA('TextLabel') or o:IsA('TextButton')) and #labels<3 then
  local label=clean(o.Text)
  if #label>0 then labels[#labels+1]=label end
 end
end
local touch=pad.CanTouch and 1 or 0
local collide=pad.CanCollide and 1 or 0
local anchored=pad.Anchored and 1 or 0
local onPart=0
local c=game:GetService('Players').LocalPlayer.Character
local r=c and c:FindFirstChild('HumanoidRootPart')
if r then
 local d=pad.CFrame:PointToObjectSpace(r.Position)
 local top=pad.Size.Y/2
 if math.abs(d.X)<=pad.Size.X/2+0.25 and math.abs(d.Z)<=pad.Size.Z/2+0.25 and d.Y>=top+0.3 and d.Y<=top+8 then onPart=1 end
end
-- Include a bounded nearby-interaction inventory; mere descendant counts are not actionable.
local details={}
if r then
 local d=pad.CFrame:PointToObjectSpace(r.Position)
 local top=pad.Size.Y/2
 -- In pad-local centimetres: x/z offset, height above top, half-width/depth.
 details[#details+1]=string.format('G:%d:%d:%d:%d:%d',
  math.floor(d.X*10+0.5),math.floor(d.Z*10+0.5),
  math.floor((d.Y-top)*10+0.5),
  math.floor(pad.Size.X*5+0.5),math.floor(pad.Size.Z*5+0.5))
end
local nearbyTouch=0
local promptCount=0
local charRoot=r
local function distFromRoot(part)
 if not charRoot or not part then return 999 end
 return math.floor((charRoot.Position-part.Position).Magnitude+0.5)
end
for _,o in ipairs(root:GetDescendants()) do
 if o:IsA('ProximityPrompt') then
  promptCount=promptCount+1
  if promptCount<=8 then
   local host=o.Parent
   if host and host:IsA('Attachment') then host=host.Parent end
   local hostPart=host and host:IsA('BasePart') and host or nil
   local enabled=o.Enabled and 'on' or 'off'
   local action=clean(o.ActionText):sub(1,18)
   local object=clean(o.ObjectText):sub(1,15)
   local hostName=hostPart and clean(hostPart.Name):sub(1,16) or 'no-part'
   local meters=distFromRoot(hostPart)
   details[#details+1]=string.format('P%s:%s:%s:%s:%d',enabled,action,object,hostName,meters)
  end
 elseif o:IsA('BasePart') and o~=pad and o.CanTouch and distFromRoot(o)<20 then
  nearbyTouch=nearbyTouch+1
  if #details<12 then
   details[#details+1]='T:'..clean(o.Name):sub(1,20)..':'..distFromRoot(o)
  end
 end
end
return string.format('SB_QUEUE_ACTIVATION:%d~%d~%d~%d~%d~%d~%d~%d~%s^%d^%s',prompts,clicks,touches,worldGuis,touch,collide,anchored,onPart,table.concat(labels,'|'),nearbyTouch,table.concat(details,'|'))
'''


def parse_activation(response: str) -> dict | None:
    if not isinstance(response, str):
        return None
    try:
        from game_intelligence import client_values
        values = client_values(response)
    except (ValueError, TypeError):
        return None
    for value in values:
        if not value.startswith(ACTIVATION_MARKER):
            continue
        import re
        match = re.fullmatch(r'SB_QUEUE_ACTIVATION:((?:\d{1,3}~){8})([A-Za-z0-9 _|\-]{0,100})(?:\^(\d{1,3})\^([A-Za-z0-9 _:|\-]{0,650}))?', value.strip())
        if not match:
            continue
        nums = [int(x) for x in match.group(1).split('~')[:8]]
        if any(x>500 for x in nums[:4]) or any(x not in (0,1) for x in nums[4:]):
            continue
        detail = [x.strip() for x in (match.group(4) or '').split('|') if x.strip()][:12]
        return dict(zip(('prompts','click_detectors','touch_transmitters','world_guis','can_touch','can_collide','anchored','over_pad'),nums), labels=[x.strip() for x in match.group(2).split('|') if x.strip()][:3], nearby_touch=int(match.group(3) or 0), interactions=detail)
    return None


def describe_activation(info: dict | None) -> str:
    if not info:
        return 'Queue activation survey unavailable; no verified interaction mechanism identified.'
    result = (f"Reached pad survey: prompts={info['prompts']}; click detectors={info['click_detectors']}; "
              f"touch transmitters={info['touch_transmitters']}; world GUIs={info['world_guis']}; "
              f"CanTouch={bool(info['can_touch'])}; standing over pad={bool(info['over_pad'])}")
    if info['labels']:
        result += '; nearby labels=' + ', '.join(info['labels'])
    if info.get('interactions'):
        geometry = next((x[2:] for x in info['interactions'] if x.startswith('G:')), None)
        if geometry:
            parts = geometry.split(':')
            if len(parts)==5:
                result += '; pad-local geometry (tenths of stud, x/z/height/half-width/half-depth)=' + '/'.join(parts)
        interactions = [x for x in info['interactions'] if not x.startswith('G:')]
        if interactions:
            result += '; interaction details=' + ', '.join(interactions[:8])
    if info.get('nearby_touch') is not None:
        result += f"; nearby touch-enabled parts={info['nearby_touch']}"
    disabled = [x for x in info.get('interactions',[]) if x.startswith('Poff:')]
    enabled = [x for x in info.get('interactions',[]) if x.startswith('Pon:')]
    if not info['can_touch'] and not info.get('nearby_touch',0) and not enabled and not info['click_detectors']:
        if disabled:
            return result + '. Ordinary touch is disabled, and the surveyed prompts are disabled (some may be unrelated or out of range). No queue activation was observed; CanTouch=False does not exclude a server-side position check. Inspect actual world-space controls or queue prerequisites.'
        return result + '. No obvious touch or prompt input found; it may be a sign or a server-side position zone. Queue activation remains unverified.'
    if info['world_guis'] and not info['prompts']:
        return result + '. World-space UI exists; normal PlayerGui scanning may miss its controls.'
    if info['can_touch']:
        return result + '. CanTouch only indicates contact eligibility, not successful server queue registration.'
    return result + '. Queue activation remains unverified.'

# Read-only inventory of *nearby* world GUI controls. A SurfaceGui in
# Workspace is not in PlayerGui and is therefore invisible to selectionOptions.
# This is evidence only: never click a button by guessing coordinates.
WORLD_UI_MARKER = 'SB_QUEUE_WORLD:'
WORLD_UI_LUA = r'''local s=getgenv().SBQueueV1
if type(s)~='table' or s.place~=game.PlaceId then return 'SB_QUEUE_WORLD:no-session' end
local pad=s.targetPart
if not pad or not pad:IsA('BasePart') or not pad:IsDescendantOf(workspace) then return 'SB_QUEUE_WORLD:no-pad' end
local scope=pad
for i=1,2 do if scope.Parent and scope.Parent~=workspace then scope=scope.Parent end end
local function anchor(o)
 local part=o.Adornee
 if part and part:IsA('Attachment') then part=part.Parent end
 if not part or not part:IsA('BasePart') then part=o:FindFirstAncestorWhichIsA('BasePart') end
 return part
end
local function near(part)
 return part and (part.Position-pad.Position).Magnitude<=18
end
local function clean(t)
 return tostring(t or ''):gsub('[^%w%s_%-]',' '):gsub('%s+',' '):sub(1,22)
end
local guis,workspaceButtons,playerButtons,promptOn,promptOff,promptFar=0,0,0,0,0,0
local samples={}
local function countButtons(gui,saveLabels)
 local found=0
 local seen=0
 for _,b in ipairs(gui:GetDescendants()) do
  seen=seen+1
  if seen>100 then break end
  if b:IsA('GuiButton') and b.Visible then
   found=found+1
   if saveLabels and #samples<3 then
    local txt=b:IsA('TextButton') and b.Text or b.Name
    samples[#samples+1]=clean(txt)
   end
  end
 end
 return found
end
local scanned=0
for _,o in ipairs(scope:GetDescendants()) do
 scanned=scanned+1
 if scanned>850 then break end
 if o:IsA('SurfaceGui') or o:IsA('BillboardGui') then
  if near(anchor(o)) and o.Enabled then
   guis=guis+1
   -- A workspace-owned SurfaceGui can display buttons without accepting input.
   workspaceButtons=workspaceButtons+countButtons(o,false)
  end
 elseif o:IsA('ProximityPrompt') then
  local part=o.Parent
  if part and part:IsA('Attachment') then part=part.Parent end
  if part and part:IsA('BasePart') then
   if near(part) then
    if o.Enabled then promptOn=promptOn+1 else promptOff=promptOff+1 end
   elseif not o.Enabled then promptFar=promptFar+1 end
  end
 end
end
local player=game:GetService('Players').LocalPlayer
local playerGui=player and player:FindFirstChildOfClass('PlayerGui')
if playerGui then
 local seen=0
 for _,gui in ipairs(playerGui:GetDescendants()) do
  seen=seen+1
  if seen>650 then break end
  if (gui:IsA('SurfaceGui') or gui:IsA('BillboardGui')) and gui.Enabled
   and near(anchor(gui)) then
   -- PlayerGui-owned, world-adorned GUI is a plausible input surface.
   playerButtons=playerButtons+countButtons(gui,true)
  end
 end
end
return string.format('SB_QUEUE_WORLD:%d~%d~%d~%d~%d~%d^%s',guis,workspaceButtons,playerButtons,promptOn,promptOff,promptFar,table.concat(samples,'|'))'''


def parse_world_ui(response: str) -> dict | None:
    """Parse a bounded, source-returned inventory, not a Lua source echo."""
    if not isinstance(response, str):
        return None
    try:
        from game_intelligence import client_values
        values = client_values(response)
    except (ValueError, TypeError):
        return None
    for value in values:
        m = re.fullmatch(r'SB_QUEUE_WORLD:((?:\d{1,3}~){5}\d{1,3})\^([A-Za-z0-9 _|\-]{0,80})', value.strip())
        if m:
            nums = [int(n) for n in m.group(1).split('~')]
            if any(n > 100 for n in nums):
                continue
            labels = [x.strip() for x in m.group(2).split('|') if x.strip()][:3]
            return dict(zip(('workspace_guis','workspace_gui_buttons','player_gui_world_buttons',
                             'nearby_enabled_prompts','nearby_disabled_prompts',
                             'distant_disabled_prompts'), nums), button_labels=labels)
    return None


def describe_world_ui(info: dict | None) -> str:
    if info is None:
        return 'World-space queue controls could not be inventoried; activation remains unverified.'
    result = (f"World-space queue survey: Workspace GUIs={info['workspace_guis']}; "
              f"display-only candidate buttons={info['workspace_gui_buttons']}; "
              f"PlayerGui world buttons={info['player_gui_world_buttons']}; "
              f"enabled prompts={info['nearby_enabled_prompts']}; "
              f"disabled prompts within 18 studs={info['nearby_disabled_prompts']}; "
              f"disabled prompts farther away={info['distant_disabled_prompts']}")
    if info['button_labels']:
        result += '; displayed button labels=' + ', '.join(info['button_labels'])
    if info['player_gui_world_buttons']:
        return result + '. PlayerGui-owned world buttons may accept input, but no unverified action was clicked.'
    if info['workspace_gui_buttons']:
        return result + '. Workspace-owned SurfaceGui buttons may be display-only; input is not established.'
    if info['nearby_enabled_prompts']:
        return result + '. Inspect the enabled prompt association and range before activation.'
    return result + '. No active world-space queue button or enabled prompt was confirmed. Signs and proximity alone cannot establish matchmaking.'


DIAG_MARKER = 'SB_QUEUE_DIAG:'

DIAG_LUA = r'''local s=getgenv().SBQueueV1
if type(s)~='table' then return 'SB_QUEUE_DIAG:not-started' end
local function n(v) return math.max(0,math.min(9999,math.floor(tonumber(v) or 0))) end
local status=tostring(s.status or 'unknown'):gsub('[^%a%-]',''):sub(1,36)
local target=tostring(s.target or ''):gsub('[^%w_%-]',''):sub(1,28)
return string.format('SB_QUEUE_DIAG:%s~%s~%d~%d~%d~%d~%d~%d~%d~%d~%d~%d',status,target,n(s.attempts),n(s.arrivals),n(s.selectionAttempts),n(s.uiCandidates),n(s.lastDistance),n(os.clock()-(s.started or os.clock())),n(s.lostPad),n(s.pathFailures),n(s.replans),n(s.stalls))'''

STATUS_LUA = r'''local s=getgenv().SBQueueV1
if type(s)~='table' then return 'SB_QUEUE_STATUS:not-started' end
if s.place~=game.PlaceId then return 'SB_QUEUE_STATUS:place-changed' end
if os.clock()-(s.started or 0)>135 then return 'SB_QUEUE_STATUS:expired' end
return 'SB_QUEUE_STATUS:'..tostring(s.status or 'unknown')'''


def parse_status(response: str, marker: str) -> str | None:
    """Extract a known, bounded status from bridge response metadata."""
    if not isinstance(response, str):
        return None
    # Connector replies can be direct strings or serialized client values.
    # Avoid treating marker text embedded in a diagnostic/echo as execution proof.
    try:
        from game_intelligence import client_values
        values = client_values(response)
    except (ValueError, TypeError):
        values = []
    for item in values:
        if item.startswith(marker):
            match = re.fullmatch(re.escape(marker) + r'([a-z-]{1,40})', item.strip())
            if match:
                return match.group(1)
    return None


def has_queue_hint(records: list[dict]) -> bool:
    """Lobby-scoped hint; not proof of a moveable queue pad."""
    names = ' '.join(str(r.get('name', '')).lower() for r in records[:512] if isinstance(r, dict))
    return ('lobby' in names or 'queue' in names) and any(w in names for w in ('pad','play','queue','join'))


def parse_candidates(response: str) -> list[dict]:
    """Parse the bounded queue-pad inventory; never accept a client echo as proof."""
    if not isinstance(response, str):
        return []
    try:
        from game_intelligence import client_values
        values = client_values(response)
    except (ValueError, TypeError):
        values = []
    for value in values:
        if not value.startswith(QUEUE_CANDIDATES_MARKER):
            continue
        body = value[len(QUEUE_CANDIDATES_MARKER):]
        if body in ('none', 'no-character', 'no-touch-capable-public-pad', 'no-public-play-surface'):
            return []
        found=[]
        for entry in body.split('|')[:5]:
            bits=entry.split('~')
            if len(bits)!=4:
                continue
            try:
                index=int(bits[0]); score=int(bits[2]); distance=int(bits[3])
            except ValueError:
                continue
            path=bits[1]
            if index!=len(found)+1 or not 0<=score<=100 or not 0<=distance<=100 or not path or len(path)>84:
                continue
            found.append({'index':index,'path':path,'score':score,'distance':distance})
        return found
    return []


def parse_qwen_choice(answer: str, count: int) -> int | None:
    """Treat model text as untrusted; accept a strict single JSON choice only."""
    if not isinstance(answer,str) or len(answer)>1200 or count<1:
        return None
    import json
    text=answer.strip()
    if text.startswith('```json') and text.endswith('```'):
        text=text[7:-3].strip()
    try:
        choice=json.loads(text)
    except (ValueError,TypeError):
        return None
    if not isinstance(choice,dict) or set(choice)!= {'pad_index'}:
        return None
    i=choice['pad_index']
    return i if type(i) is int and 1<=i<=count else None


def parse_diagnostics(response: str) -> dict | None:
    """Read only bounded status values returned by client Lua (never echoed source)."""
    if not isinstance(response, str):
        return None
    try:
        from game_intelligence import client_values
        values = client_values(response)
    except (ValueError, TypeError):
        return None
    for value in values:
        if not value.startswith(DIAG_MARKER):
            continue
        match = re.fullmatch(r'SB_QUEUE_DIAG:([a-z-]{1,36})~([A-Za-z0-9_-]{0,28})~(\d{1,4})~(\d{1,4})~(\d{1,4})~(\d{1,4})~(\d{1,4})~(\d{1,4})(?:~(\d{1,4}))?(?:~(\d{1,4})~(\d{1,4})~(\d{1,4}))?',value.strip())
        if match:
            status, target, *numbers = match.groups()
            attempts, arrivals, selections, ui_options, distance, elapsed = map(int,numbers[:6])
            lost_pad = int(numbers[6]) if len(numbers)>6 and numbers[6] is not None else 0
            path_failures = int(numbers[7]) if len(numbers)>7 and numbers[7] is not None else 0
            replans = int(numbers[8]) if len(numbers)>8 and numbers[8] is not None else 0
            stalls = int(numbers[9]) if len(numbers)>9 and numbers[9] is not None else 0
            return {'status':status,'target':target,'attempts':attempts,'arrivals':arrivals,'selections':selections,'ui_options':ui_options,'distance':distance,'elapsed':elapsed,'lost_pad':lost_pad,'path_failures':path_failures,'replans':replans,'stalls':stalls}
    return None


def describe_diagnostics(info: dict | None) -> str:
    if not info:
        return 'Queue diagnostics unavailable from the connected client.'
    text = (f"Queue diagnostics: status={info['status']}; pad={info['target'] or 'unknown'}; "
            f"attempts={info['attempts']}; reached={info['arrivals']}; "
            f"UI options={info['ui_options']}; selections attempted={info['selections']}; "
            f"last horizontal distance={info['distance']} studs; elapsed={info['elapsed']}s")
    if info['status']=='activation-unconfirmed':
        return text + '. Reached a pad, but no verified queue activation or teleport followed. Investigate its world-space controls or matchmaking requirements instead of retrying other pads.'
    if info['status']=='prompt-ambiguous':
        return text + '. Multiple public queue prompts were visible; no option was activated.'
    if info.get('stalls',0)>0:
        return text + f". Navigation stalled {info['stalls']} time(s), with {info.get('replans',0)} path replans and {info.get('path_failures',0)} path failures; the avatar could not reach the final pad."
    if info.get('lost_pad',0)>0:
        return text + f". Left or was ejected from a queue pad {info['lost_pad']} time(s); queue activation may require a UI choice or server-side conditions."
    if info['arrivals'] == 0:
        return text + '. Character never reached a detected pad; check navigation or obstacles.'
    if info['ui_options'] > 0 and info['selections'] == 0:
        return text + '. A selection UI was visible but not activated; inspect the game-specific controls.'
    if info['selections'] > 0:
        return text + '. A UI selection was attempted, but no verified teleport followed.'
    if info['distance']>8:
        return text + '. An earlier pad was reached, but the last attempted pad was not; check pathfinding, ejection or pad choice.'
    return text + '. Pad was reached but no verified queue activation or teleport followed.'

# Read the visible in-game queue buttons *after* the character enters a pad.
# The Lua state stores actual GuiButton references; this exports display hints only.
UI_CANDIDATES_MARKER = 'SB_QUEUE_UI:'
QUEUE_UI_CANDIDATES_LUA = r"""local s=getgenv().SBQueueV1
if type(s)~='table' or s.place~=game.PlaceId then return 'SB_QUEUE_UI:none' end
local list=s.uiList
if type(list)~='table' or #list==0 then return 'SB_QUEUE_UI:none' end
local out={}
for i=1,math.min(#list,6) do
 local o=list[i].button
 if o and o.Parent and o:IsA('GuiButton') then
  local label=tostring(list[i].label or (o:IsA('TextButton') and o.Text or o.Name))
  label=tostring(label):gsub('[~|\r\n]',' '):sub(1,45)
  local path=o:GetFullName():gsub('[~|\r\n]',' '):sub(-70)
  out[#out+1]=string.format('%d~%s~%s',i,label,path)
 end
end
return 'SB_QUEUE_UI:'..table.concat(out,'|')"""


def parse_ui_candidates(response: str) -> list[dict]:
    if not isinstance(response,str): return []
    try:
        from game_intelligence import client_values
        values=client_values(response)
    except (ValueError,TypeError):
        return []
    for value in values:
        if not value.startswith(UI_CANDIDATES_MARKER): continue
        body=value[len(UI_CANDIDATES_MARKER):]
        if body=='none': return []
        found=[]
        for entry in body.split('|')[:6]:
            bits=entry.split('~')
            if len(bits)!=3: continue
            try: index=int(bits[0])
            except ValueError: continue
            if index!=len(found)+1 or not bits[1].strip() or len(bits[1])>45 or not bits[2].strip() or len(bits[2])>70: continue
            found.append({'index':index,'label':bits[1],'path':bits[2]})
        return found
    return []


def parse_ui_choice(text: str, count: int) -> int | None:
    import json
    if not isinstance(text,str) or len(text)>500 or not 1<=count<=6: return None
    try: val=json.loads(text.strip())
    except (ValueError,TypeError): return None
    if not isinstance(val,dict) or set(val)!={'option_index'}: return None
    idx=val['option_index']
    return idx if type(idx) is int and 1<=idx<=count else None
