#!/usr/bin/env python3
"""Move anti-AFK to the top of the served connector and make it robust."""
import sys

PATH = "/home/ubuntu/mcp-mobile/mobile-connector.luau"
src = open(PATH, encoding="utf-8").read()

# 1. drop our previously appended tail block (it never ran: the connector
#    body above it does not return control)
marker = "\n-- [anti-afk] keeps the session alive so Roblox does not idle-kick."
if marker in src:
    src = src[: src.index(marker)].rstrip("\n") + "\n"

# 2. enable the connector's built-in anti-AFK for everyone
head = '''
-- [anti-afk] enabled for every load; runs before the connector body so the
-- idle guard cannot be skipped and does not depend on the connector returning.
getgenv().MCP_EnableAntiAFK = true
task.spawn(function()
    if getgenv().__antiAfkRunning then
        return
    end
    getgenv().__antiAfkRunning = true
    local Players = game:GetService("Players")
    local player = Players.LocalPlayer
    local flip = false

    local function nudge()
        local touched = false
        pcall(function()
            local vu = game:GetService("VirtualUser")
            vu:CaptureController()
            vu:ClickButton2(Vector2.new())
            touched = true
        end)
        pcall(function()
            local vim = game:GetService("VirtualInputManager")
            flip = not flip
            local x = flip and 420 or 460
            vim:SendMouseMoveEvent(x, 300, game)
            touched = true
        end)
        if not touched then
            pcall(function()
                if type(keypress) == "function" then
                    keypress(0x20)
                end
            end)
        end
    end

    pcall(function()
        player.Idled:Connect(nudge)
    end)

    while task.wait(90) do
        if not player or not player.Parent then
            return
        end
        nudge()
    end
end)
'''

src = head + src
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("anti-afk moved to top; lines:", src.count("\n") + 1)
