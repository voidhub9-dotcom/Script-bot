"""Fulfillment must judge the control, not the wording alone.

A script that invoked an observed remote behind a control titled "Manual Sweep"
was reported as a settings/unload-only shell because the action vocabulary did
not contain ordinary gameplay verbs. The reverse gap mattered too: once "sweep"
matched, a one-shot button could satisfy an "auto" request.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from request_fulfillment import fulfillment_report  # noqa: E402

BUTTON = '''
local lib = dofile("x")
local win = lib:Window({Subtitle = "Demo"})
local s = win:Tab({Name = "Utilities"}):Section({Title = "Sweeping"})
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Take = ReplicatedStorage:FindFirstChild("Remotes")
Take = Take and Take:FindFirstChild("TakeDust_Take")
if Take and not Take:IsA("RemoteEvent") then Take = nil end
s:Button({Text = "Manual Sweep", Callback = function()
  if Take then pcall(function() Take:FireServer() end) end
end})
'''

TOGGLE = '''
local lib = dofile("x")
local win = lib:Window({Subtitle = "Demo"})
local s = win:Tab({Name = "Utilities"}):Section({Title = "Auto Sweep"})
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Take = ReplicatedStorage:FindFirstChild("Remotes")
Take = Take and Take:FindFirstChild("TakeDust_Take")
if Take and not Take:IsA("RemoteEvent") then Take = nil end
local connection = nil
s:Toggle({Text = "Auto Sweep", Callback = function(state)
  if state then
    if connection then return end
    local last = 0
    connection = game:GetService("RunService").Heartbeat:Connect(function()
      local now = os.clock()
      if now - last < 1 then return end
      last = now
      if Take then pcall(function() Take:FireServer() end) end
    end)
  else
    if connection then connection:Disconnect(); connection = nil end
  end
end})
'''

UNLOAD_ONLY = '''
local lib = dofile("x")
local win = lib:Window({Subtitle = "Demo"})
win:Tab({Name = "UI Settings"}):Section({Title = "Settings"}):Button({Text = "Unload Script",
  Callback = function() win:Destroy() end})
'''


def issues(script: str, request: str) -> list[str]:
    return list(fulfillment_report(script, request)["issues"])


def test_gameplay_verb_is_recognized():
    assert not issues(BUTTON, "Sweep")


def test_manual_button_does_not_satisfy_auto_request():
    found = issues(BUTTON, "Auto Sweep")
    assert any("toggle" in i for i in found), found


def test_toggle_loop_satisfies_auto_request():
    assert not issues(TOGGLE, "Auto Sweep")


def test_unload_only_shell_still_rejected():
    assert any("no implemented gameplay utility" in i for i in issues(UNLOAD_ONLY, "Auto Sweep"))


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
