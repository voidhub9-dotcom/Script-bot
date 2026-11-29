import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from feature_audit import audit_script
from pipeline import _script_issues
BASE = '''local lib = loadstring(game:HttpGet("https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"))()
local win
local function unload() if win then win:Destroy() end getgenv().SnowyStudiosUnload=nil end
getgenv().SnowyStudiosUnload=unload
win=lib:Window({Subtitle="Demo"})
local tab=win:Tab({Name="UI Settings"})
local sec=tab:Section({Title="T",Column=1})
'''
class SafetyTests(unittest.TestCase):
 def test_per_frame_helper_and_direct_unsafe_lookup(self):
  src=BASE+'''sec:Toggle({Text="Collect",Callback=function(value)
   if value then
    local function collectMoney()
      local r=game.ReplicatedStorage.Remotes.Collect_Money
      if r then pcall(function() r:FireServer() end) end
    end
    local c=game:GetService("RunService").Heartbeat:Connect(function()
      if not running then return end
      collectMoney()
    end)
  else running=nil end
 end})'''
  codes={f.code for f in audit_script(src).findings}
  self.assertTrue({'UNTHROTTLED_FRAME_REMOTE','UNSAFE_REMOTE_LOOKUP','TOGGLE_CONNECTION_LEAK'} <= codes,codes)
  self.assertTrue(any('per-frame' in x for x in _script_issues(src)))
 def test_throttled_and_cleanup_allowed(self):
  src=BASE+'''sec:Toggle({Text="Safe",Callback=function(value)
  if value then
    local elapsed=0
    local conn=game:GetService("RunService").Heartbeat:Connect(function(dt)
      elapsed=elapsed+dt
      if elapsed < 3 then return end
      elapsed=0
      remote:FireServer()
    end)
  else
    if conn then conn:Disconnect() end
  end
end})'''
  codes={f.code for f in audit_script(src).findings}
  self.assertNotIn('UNTHROTTLED_FRAME_REMOTE',codes)
  self.assertNotIn('TOGGLE_CONNECTION_LEAK',codes)
 def test_comments_are_ignored(self):
  codes={f.code for f in audit_script(BASE+'-- game.ReplicatedStorage.Remotes.X\n-- Heartbeat:Connect(function() remote:FireServer() end)\n').findings}
  self.assertNotIn('UNSAFE_REMOTE_LOOKUP',codes)
  self.assertNotIn('UNTHROTTLED_FRAME_REMOTE',codes)
if __name__=='__main__': unittest.main()
