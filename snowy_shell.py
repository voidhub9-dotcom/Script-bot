"""Deterministic opt-in Snowy assembler for small separately reviewed modules.

The legacy generation path remains in place until this shell passes live
Snowy/UGPhone acceptance. This assembler is not an untrusted-code sandbox.
"""
from __future__ import annotations
from dataclasses import dataclass
import json
import re
from feature_audit import _lexical_masks


@dataclass(frozen=True)
class FeatureModule:
    feature_id: str
    title: str
    # A factory body returning {run=function(ctx) ... end, stop=function() ... end}.
    # Repeating work must use ctx.every(); connections must use ctx.track().
    source: str


def _quote(text: str) -> str:
    # ASCII JSON escapes for control characters are not all Lua escapes.
    return '"'+''.join(('\\'+str(b).zfill(3)) for b in text.encode('utf-8'))+'"'


def assemble(place_id: int, title: str, modules: list[FeatureModule]) -> str:
    if type(place_id) is not int or place_id<=0 or len(modules)>5:
        raise ValueError('positive place ID and at most five modules required')
    ids=set();parts=[]
    for module in modules:
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',module.feature_id) or module.feature_id in ids:
            raise ValueError('unique module identifiers required')
        ids.add(module.feature_id)
        if not module.title.strip() or len(module.title)>100 or len(module.source.encode())>6000:
            raise ValueError('module title/source limit exceeded')
        _,code=_lexical_masks(module.source)
        if (not code.lstrip().startswith('return {') or
            re.search(r'\b(?:while|repeat|loadstring|getgenv)\b|\btask\s*[.:]|\bcoroutine\s*[.:]|:Connect\s*\(|:(?:Window|Tab|Section|Button|Toggle)\s*\(',code)):
            raise ValueError('module must return callbacks and use shell-owned scheduling/connections')
        parts.append('''do
 local module = (function()
%s
 end)()
 assert(type(module)=='table' and type(module.run)=='function', 'module run callback required')
 local ctx = newContext()
 contexts[#contexts+1] = ctx
 if type(module.stop)=='function' then ctx.stop = module.stop end
 actions:Button({Text=%s, ButtonText="Run", Callback=function()
  if not alive then return end
  ctx:cancel()
  ctx.active=true
  local ok,err=pcall(module.run,ctx)
  if not ok then ctx:cancel(); warn(err) end
 end})
end''' % (module.source,_quote(module.title+' [untested]')))
    return _SHELL.replace('__PLACE__',str(place_id)).replace('__TITLE__',_quote(title)).replace('__MODULES__','\n'.join(parts))


_SHELL = r'''-- ScriptBot deterministic shell v1; gameplay behavior unverified.
if game.PlaceId ~= __PLACE__ then error('wrong target place') end
local env = getgenv()
local old = env.SnowyStudiosUnload
if type(old)=='function' then pcall(old) end
local win
local alive = true
local contexts = {}
local unload
local function newContext()
 local ctx = {active=false,threads={},connections={}}
 function ctx:cancel()
  local wasActive=self.active
  self.active=false
  for _,thread in ipairs(self.threads) do if thread~=coroutine.running() then pcall(task.cancel,thread) end end
  self.threads={}
  for _,connection in ipairs(self.connections) do pcall(function() connection:Disconnect() end) end
  self.connections={}
  if wasActive and self.stop then pcall(self.stop) end
 end
 function ctx:track(signal,fn)
  assert(self.active and alive, 'module stopped')
  local connection=signal:Connect(function(...)
   if self.active and alive then
    local ok,err=pcall(fn,...)
    if not ok then self:cancel();warn(err) end
   end
  end)
  self.connections[#self.connections+1]=connection
  return connection
 end
 function ctx:every(seconds,fn)
  assert(type(seconds)=='number' and seconds>=0.1 and seconds<=60, 'interval out of bounds')
  local thread=task.defer(function()
   while alive and self.active do
    task.wait(seconds)
    if not alive or not self.active then break end
    local ok,err=pcall(fn)
    if not ok then self:cancel();warn(err);break end
   end
  end)
  self.threads[#self.threads+1]=thread
 end
 return ctx
end
unload=function()
 if not alive then return end
 alive=false
 for _,ctx in ipairs(contexts) do ctx:cancel() end
 if win and win.Destroy then pcall(function() win:Destroy() end) end
 if env.SnowyStudiosUnload==unload then env.SnowyStudiosUnload=nil end
end
local ok,err=pcall(function()
 local lib=loadstring(game:HttpGet('https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi'))()
 assert(type(lib)=='table' and type(lib.Window)=='function','Snowy library unavailable')
 win=lib:Window({Subtitle=__TITLE__,Keybind=Enum.KeyCode.RightControl,Width=720,Height=600,MinHeight=340,MaxHeight=700})
 local tab=win:Tab({Name='Features',Icon='settings'})
 local actions=tab:Section({Title='Features (untested)',Column=1})
 __MODULES__
 local settings=win:Tab({Name='UI Settings',Icon='settings'})
 local controls=settings:Section({Title='Settings',Column=1})
 controls:Button({Text='Unload Script',ButtonText='Unload',Callback=function() unload() end})
 getgenv().SnowyStudiosUnload=unload
end)
if not ok then unload();warn(err);return end
print('SnowyStudios loaded for __PLACE__')
'''
