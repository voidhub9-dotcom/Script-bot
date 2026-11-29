#!/usr/bin/env python3
"""Append an anti-AFK block to the served connector, once."""
import sys

PATH = "/home/ubuntu/mcp-mobile/mobile-connector.luau"
MARK = "-- [anti-afk]"

BLOCK = '''
-- [anti-afk] keeps the session alive so Roblox does not idle-kick.
task.spawn(function()
    if getgenv().__antiAfkRunning then
        return
    end
    getgenv().__antiAfkRunning = true
    local VirtualUser = game:GetService("VirtualUser")
    local player = game:GetService("Players").LocalPlayer
    local function nudge()
        pcall(function()
            VirtualUser:CaptureController()
            VirtualUser:ClickButton2(Vector2.new())
        end)
    end
    pcall(function()
        player.Idled:Connect(nudge)
    end)
    while task.wait(120) do
        if not player or not player.Parent then
            return
        end
        nudge()
    end
end)
'''

src = open(PATH, encoding="utf-8").read()
if MARK in src:
    print("already present")
    sys.exit(0)
open(PATH, "w", encoding="utf-8", newline="").write(src.rstrip("\n") + "\n" + BLOCK)
print("appended anti-afk to", PATH)
