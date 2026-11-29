"""In-game health monitoring: stalled, dead, displaced — and not actually playing.

The probe is read-only: it samples the avatar twice to measure real movement,
reads health and humanoid state, and digests the player's leaderstats so the
monitor can tell "alive and walking" from "actually earning this round".

Recovery is decided by ``monitor_decision``, which is pure so its thresholds can
be exercised without a Roblox client.
"""
from __future__ import annotations

import re

MARKER = 'SB_MONITOR:'

# Bounded, read-only: one position sample, a 1.2 s wait, a second sample, plus a
# digest of up to four numeric leaderstats (no values are interpreted as text).
MONITOR_LUA = r'''local p=game:GetService('Players').LocalPlayer
local c=p and p.Character
local h=c and c:FindFirstChildOfClass('Humanoid')
local r=c and c:FindFirstChild('HumanoidRootPart')
if not r or not h then return 'SB_MONITOR:no-character' end
local a=r.Position
task.wait(1.2)
local c2=p and p.Character
local r2=c2 and c2:FindFirstChild('HumanoidRootPart')
local moved=r2 and (r2.Position-a).Magnitude or 0
local hp=math.floor(math.max(0,math.min(9999,h.Health))+0.5)
local st=tostring(h:GetState()):gsub('Enum%.HumanoidStateType%.',''):gsub('[^%a]',''):sub(1,12)
if #st==0 then st='Unknown' end
local stats={}
local seen=0
for _,folder in ipairs(p:GetChildren()) do
 local low=string.lower(tostring(folder.Name))
 if folder:IsA('Folder') and (low=='leaderstats' or low=='stats') then
  for _,s in ipairs(folder:GetChildren()) do
   seen=seen+1
   if seen>4 then break end
   local value=tonumber(s.Value)
   local key=tostring(s.Name):gsub('[^%w]',''):sub(1,8)
   if value and #key>0 then
    stats[#stats+1]=string.format('%s:%d',key,math.floor(math.max(0,math.min(999999999,value))))
   end
  end
 end
end
return string.format('SB_MONITOR:%d~%d~%s~%d~%s',game.PlaceId,hp,st,(moved>0.6 and 1 or 0),table.concat(stats,'|'))
'''

# A confined nudge: jump and step a few studs. Never teleports the avatar.
NUDGE_LUA = r'''local p=game:GetService('Players').LocalPlayer
local c=p and p.Character
local h=c and c:FindFirstChildOfClass('Humanoid')
local r=c and c:FindFirstChild('HumanoidRootPart')
if not h or not r or h.Health<=0 then return 'SB_NUDGE:no-character' end
local dir=Vector3.new((math.random()-0.5)*2,0,(math.random()-0.5)*2)
if dir.Magnitude<0.1 then dir=Vector3.new(1,0,0) end
pcall(function() h.Jump=true end)
pcall(function() h:MoveTo(r.Position+dir.Unit*6) end)
return 'SB_NUDGE:sent'
'''

_LINE = re.compile(
    r'SB_MONITOR:(\d{1,16})~(\d{1,4})~([A-Za-z]{1,12})~([01])'
    r'(?:~([A-Za-z0-9_:|]{0,120}))?')
_STAT = re.compile(r'([A-Za-z0-9_]{1,10}):(\d{1,9})')


def _parse_progress(blob: str | None) -> dict[str, int]:
    if not blob:
        return {}
    out: dict[str, int] = {}
    for name, value in _STAT.findall(blob):
        out[name] = int(value)
    return out


def parse_monitor(response: str | None) -> dict | None:
    """Return {place, health, state, moving, progress} from a probe reply."""
    if not isinstance(response, str):
        return None
    match = _LINE.search(response)
    if not match:
        return None
    return {
        'place': int(match.group(1)),
        'health': int(match.group(2)),
        'state': match.group(3),
        'moving': match.group(4) == '1',
        'progress': _parse_progress(match.group(5)),
    }


def progress_increased(previous: dict | None, current: dict | None) -> bool | None:
    """True if any shared counter rose, False if none did, None if incomparable.

    ``None`` covers three cases that must not count as a stall: no usable
    leaderstats at all, no counter shared between the samples, and a reset
    (a counter went down because a new round started).
    """
    if not previous or not current:
        return None
    shared = set(previous) & set(current)
    if not shared:
        return None
    if any(current[key] < previous[key] for key in shared):
        return None  # counters were reset (a new round); that is not a stall
    return any(current[key] > previous[key] for key in shared)


def monitor_decision(info: dict | None, lobby: int, still_checks: int,
                     dead_seconds: float, nudges: int, *, stalled_checks: int = 0,
                     dead_grace: float = 60.0, max_nudges: int = 3,
                     max_stalled: int = 5) -> str:
    """Choose one action for this sample.

    offline      - no readable client state
    in-lobby     - back in the lobby; the requeue loop owns that case
    ok           - alive, moving and earning
    nudge        - alive but stationary; a nudge is still allowed
    wait-respawn - dead, but Roblox respawns on its own shortly
    stalled      - alive and moving but no counter has risen for too long
    escalate     - dead too long, or stationary through every nudge
    """
    if not info:
        return 'offline'
    place = int(info.get('place') or 0)
    if place <= 0:
        return 'offline'
    if lobby > 0 and place == lobby:
        return 'in-lobby'
    if int(info.get('health') or 0) <= 0:
        return 'wait-respawn' if dead_seconds < dead_grace else 'escalate'
    if not info.get('moving'):
        return 'nudge' if nudges < max_nudges else 'escalate'
    if stalled_checks >= max_stalled:
        return 'stalled'
    return 'ok'
