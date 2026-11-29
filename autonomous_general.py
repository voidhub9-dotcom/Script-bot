"""Unattended, read-only general utility fallback.

This is deliberately NOT a substitute for unsupported gameplay automation.
It is an observable utility for games where no verified remote call contract exists.
Nothing here transmits gameplay actions or silently spends currency.
"""
from __future__ import annotations


def build_readonly_hub(place_id: int, game_title: str) -> str:
    if type(place_id) is not int or place_id < 1:
        raise ValueError('valid Roblox place ID required')
    from pipeline import _lua_string
    game_name = _lua_string(game_title[:100])
    return r'''-- ScriptBot autonomous read-only fallback; gameplay automation NOT verified.
if game.PlaceId ~= __PLACE__ then error("wrong Roblox place") end
local env = getgenv()
if type(env.SnowyStudiosUnload) == "function" then pcall(env.SnowyStudiosUnload) end
local Players = game:GetService("Players")
local LocalPlayer = Players.LocalPlayer
local window
local alive = true
local function unload()
 if not alive then return end
 alive = false
 if window and window.Destroy then pcall(function() window:Destroy() end) end
 if env.SnowyStudiosUnload == unload then env.SnowyStudiosUnload = nil end
end
-- Bind unload before creating GUI to support the bridge's readiness inspection.
getgenv().SnowyStudiosUnload = unload
local ok,err = pcall(function()
 local lib = loadstring(game:HttpGet("https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"))()
 assert(type(lib) == "table" and type(lib.Window) == "function", "Snowy unavailable")
 window = lib:Window({Subtitle = __GAME__, Keybind = Enum.KeyCode.RightControl,
  Width = 720, Height = 600, MinHeight = 340, MaxHeight = 700})
 local tab = window:Tab({Name = "Read-only Utilities", Icon = "monitor"})
 local info = tab:Section({Title = "Game and Player Inspection (read-only)", Column = 1})
 local function notify(title, message)
  if not alive then return end
  print("[ScriptBot " .. title .. "] " .. tostring(message))
  window:Notify({Type = "info", Title = title, Text = tostring(message):sub(1, 350), Duration = 7})
 end
 info:Button({Text="Game & Server Info", ButtonText="Inspect", Callback=function()
  notify("Game Info", "Place " .. game.PlaceId .. " | server " .. tostring(game.JobId):sub(1, 12))
 end})
 info:Button({Text="Player Stats", ButtonText="Inspect", Callback=function()
  local s = LocalPlayer and LocalPlayer:FindFirstChild("leaderstats")
  if not s then notify("Player Stats", "No leaderstats exposed by this game"); return end
  local items = {}
  for _,v in ipairs(s:GetChildren()) do
   if #items >= 12 then break end
   if v:IsA("ValueBase") then items[#items+1] = v.Name .. ": " .. tostring(v.Value) end
  end
  notify("Player Stats", #items > 0 and table.concat(items, " | ") or "No readable values")
 end})
 info:Button({Text="Character Status", ButtonText="Inspect", Callback=function()
  local char = LocalPlayer and LocalPlayer.Character
  local root = char and char:FindFirstChild("HumanoidRootPart")
  local humanoid = char and char:FindFirstChildOfClass("Humanoid")
  if not char then notify("Character", "Character unavailable"); return end
  local bits = {}
  if humanoid then bits[#bits+1] = "Health " .. math.floor(humanoid.Health)
   bits[#bits+1] = "WalkSpeed " .. math.floor(humanoid.WalkSpeed) end
  if root then local p = root.Position
   bits[#bits+1] = string.format("Position %.1f,%.1f,%.1f",p.X,p.Y,p.Z) end
  notify("Character", table.concat(bits," | "))
 end})
 info:Button({Text="Nearby Prompts", ButtonText="Inspect", Callback=function()
  local char = LocalPlayer and LocalPlayer.Character
  local root = char and char:FindFirstChild("HumanoidRootPart")
  if not root then notify("Prompts", "No character position"); return end
  local nearby = {}
  -- Bounded read-only scan; never activate a prompt.
  local queue = {workspace}
  local cursor = 1
  local seen = 0
  while cursor <= #queue and seen < 1200 and #nearby < 8 do
   local obj = queue[cursor]
   cursor = cursor + 1
   seen = seen + 1
   if obj:IsA("ProximityPrompt") then
    local parent = obj.Parent
    local pos = parent and (parent:IsA("BasePart") and parent.Position or nil)
    if pos and (pos-root.Position).Magnitude <= 40 then
     nearby[#nearby+1] = tostring(obj.ActionText ~= "" and obj.ActionText or obj.Name):sub(1,30)
    end
   end
   if #queue < 1200 then
    local okChildren,children = pcall(function() return obj:GetChildren() end)
    if okChildren then
     for _,child in ipairs(children) do
      if #queue >= 1200 then break end
      queue[#queue+1] = child
     end
    end
   end
  end
  notify("Nearby Prompts", #nearby > 0 and table.concat(nearby," | ") or "None in sampled area")
 end})
 local settings = window:Tab({Name="UI Settings",Icon="settings"})
 local controls = settings:Section({Title="Settings",Column=1})
 controls:Button({Text="Unload Script",ButtonText="Unload",Callback=function() unload() end})
end)
if not ok then unload(); warn("Read-only Snowy hub startup failed: " .. tostring(err)); return end
print("SnowyStudios loaded for __PLACE__")
'''.replace('__PLACE__', str(place_id)).replace('__GAME__', game_name)
