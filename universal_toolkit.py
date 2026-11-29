"""Deterministic universal toolkit: engine-level features that need no per-game evidence.

Why this exists: when a game exposes no observed remote contract, the model path cannot honestly
write game-specific automation, and the old fallback delivered only four read-only inspections.
Everything below uses standard Roblox client APIs (Humanoid, Camera, Lighting, Players, input),
never a game's remotes, so it needs no per-game data. It also never fires or invokes a remote.

What it does NOT do: it does not know any game's mechanics, so it cannot farm, sell, collect or
otherwise automate a specific game. It is delivered labelled as untested in-game; games that
override these properties from their own scripts, or that run server-side checks, can still
fight individual features. Behavior must be confirmed per game.
"""
from __future__ import annotations

# (tab, feature, one-line description). Used for delivery reports; the Lua below is the source of truth.
FEATURES: tuple[tuple[str, str, str], ...] = (
    ("Movement", "Walk speed", "Humanoid.WalkSpeed with re-apply after game resets and respawn"),
    ("Movement", "Jump power", "JumpPower or JumpHeight depending on the humanoid's model"),
    ("Movement", "Infinite jump", "Re-jumps on JumpRequest"),
    ("Movement", "Custom gravity", "Workspace.Gravity, restored on off"),
    ("Movement", "Fly", "LinearVelocity flight steered by the move stick/WASD and camera pitch; works on touch"),
    ("Movement", "Noclip", "Disables character collisions each physics step and restores them"),
    ("Movement", "Click teleport", "Ctrl+Click on desktop or tap in world on touch"),
    ("Visuals", "Player ESP", "Highlight + name/health/distance tag, nearest 30, team colors, distance limit"),
    ("Visuals", "Fullbright", "Lighting overrides re-applied against the game, restored on off"),
    ("Visuals", "Custom field of view", "Camera FOV applied after the default camera script"),
    ("Visuals", "Camera zoom unlock", "Removes zoom limits and forces classic camera mode"),
    ("Combat", "Aim assist", "FOV-limited, smoothed camera aim with team and line-of-sight checks (uncalibrated)"),
    ("Automation", "Auto prompts", "Fires nearby ProximityPrompts (collect, sell, open, claim) like a player; keyword filter; skips Robux/gamepass/VIP"),
    ("Automation", "Instant prompts", "Sets HoldDuration to 0 on matching prompts, restored on off"),
    ("Automation", "Auto click detectors", "Fires nearby ClickDetectors"),
    ("Automation", "Auto touch pickups", "Touch contact with nearby touch-triggered pickups"),
    ("Automation", "Go to nearest target", "Moves next to the nearest matching prompt or click target when none is in range"),
    ("Utility", "Go to player / Spectate", "Teleport next to, or watch, a player by name"),
    ("Utility", "Anti-AFK", "Answers the Idled event through VirtualUser"),
    ("Utility", "Low graphics", "Drops the render quality level, restored on off"),
    ("Utility", "Reset / Rejoin / Server hop / Copy rejoin script", "Session helpers; hop reads the public server list"),
    ("Inspect", "Game, stats, character, nearby prompts", "Read-only inspections carried over from the old fallback hub"),
)

UNIVERSAL_SCRIPT_LABEL = "UNIVERSAL TOOLKIT — engine-level features, no game-specific automation"


def _lua_value(value, depth: int = 0) -> str:
    """Serialize validated Python data as a Lua literal. Strings go through _lua_string; nothing is eval'd."""
    from pipeline import _lua_string  # local import: pipeline imports this module
    if depth > 6:
        raise ValueError("learned data nested too deeply")
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError("non-finite number in learned data")
        return repr(value)
    if isinstance(value, str):
        return _lua_string(value)
    if isinstance(value, (list, tuple)):
        return "{" + ", ".join(_lua_value(v, depth + 1) for v in value) + "}"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if not isinstance(key, str) or not key.isidentifier():
                raise ValueError("learned data keys must be identifiers")
            parts.append(f"{key} = {_lua_value(item, depth + 1)}")
        return "{" + ", ".join(parts) + "}"
    raise ValueError(f"unsupported learned data type: {type(value).__name__}")


def build_universal_toolkit(place_id: int, game_title: str, learned: dict | None = None) -> str:
    """Return the complete Snowy-based Luau script for any experience.

    `learned` (from game_profile.decide()['learned']) adds a Learned tab whose features and exact
    targets come from a dump of this game. Without it the script is the generic engine-level toolkit.
    """
    if type(place_id) is not int or place_id < 1:
        raise ValueError("valid Roblox place ID required")
    import re
    from pipeline import _lua_string  # local import: pipeline imports this module
    values = {"PLACE": str(place_id), "GAME": _lua_string((game_title or "Roblox")[:100]),
              "LEARNED": _lua_value(learned) if learned else "nil",
              "LEARNED_ENGINE": _LEARNED_ENGINE if learned else "", "LEARNED_UI": _LEARNED_UI if learned else ""}
    # one pass, so text inside learned data can never be mistaken for another placeholder
    return re.sub(r"__(PLACE|GAME|LEARNED_ENGINE|LEARNED_UI|LEARNED)__", lambda m: values[m.group(1)], _LUA)


_LUA = r'''
-- ScriptBot universal toolkit: engine-level client features only. No game-specific remotes, so it
-- runs in any experience; behavior inside a given game is NOT verified until it is tested there.
local env = getgenv()
if type(env.SnowyStudiosUnload) == "function" then pcall(env.SnowyStudiosUnload) end
if not game:IsLoaded() then game.Loaded:Wait() end

local BUILT_FOR_PLACE = __PLACE__
local GAME_NAME = __GAME__
local LEARNED = __LEARNED__

local function getService(name)
 local ok, service = pcall(function() return game:GetService(name) end)
 if ok then return service end
 return nil
end
local Players = getService("Players")
local RunService = getService("RunService")
local UserInputService = getService("UserInputService")
local Lighting = getService("Lighting")
local TeleportService = getService("TeleportService")
local PathfindingService = getService("PathfindingService")
local HttpService = getService("HttpService")
local CoreGui = getService("CoreGui")
local VirtualUser = getService("VirtualUser")
local Workspace = workspace
local LocalPlayer = Players and Players.LocalPlayer
if Players and not LocalPlayer then
 local started = os.clock()
 repeat task.wait(0.1); LocalPlayer = Players.LocalPlayer until LocalPlayer or os.clock() - started > 10
end
if not (Players and RunService and UserInputService and Lighting and LocalPlayer) then
 warn("[ScriptBot] a required Roblox service is unavailable; nothing was loaded")
 return
end
if game.PlaceId ~= BUILT_FOR_PLACE then
 warn("[ScriptBot] built for place " .. tostring(BUILT_FOR_PLACE) .. ", running in " .. tostring(game.PlaceId) .. "; engine-level features still apply")
end

local alive = true
local win
local unload
local setFeature
local features = {}
local F = {}
local opts = {
 walkSpeed = 50, jumpPower = 100, flySpeed = 60, gravity = 100, fov = 90,
 espDistance = 1500, espNames = true, espHealth = true, espRange = true, espHideTeam = false,
 aimFov = 150, aimSmooth = 6, aimPart = "Head", aimTeamCheck = true, aimWallCheck = true,
 aimMode = (UserInputService.TouchEnabled and not UserInputService.MouseEnabled) and "Always on" or "Hold right mouse",
 targetName = "",
 travelSpeed = 150, travelTeleport = false,
}
local cancelTravel -- defined with the travel helpers below; features switch it off on stop
local ENEMY_COLOR = Color3.fromRGB(255, 70, 70)

local function notify(kind, title, text)
 if not alive or not win then return end
 pcall(function() win:Notify({Type = kind, Title = title, Text = tostring(text):sub(1, 300), Duration = 5}) end)
end

local function disconnectAll(list)
 for i = #list, 1, -1 do
  local connection = list[i]
  list[i] = nil
  if connection then pcall(function() connection:Disconnect() end) end
 end
end

local function newFeature(name, start, stop)
 local feature = {name = name, on = false, errors = 0, conns = {}, charConns = {}, start = start, stop = stop}
 features[#features + 1] = feature
 return feature
end

-- Wrap a callback: skipped when the feature is off, errors are contained, and a feature that keeps
-- failing switches itself off instead of spamming the console every frame.
local function guarded(feature, fn)
 return function(...)
  if not alive or not feature.on then return end
  local ok, err = pcall(fn, ...)
  if not ok then
   feature.errors = feature.errors + 1
   warn("[ScriptBot " .. feature.name .. "] " .. tostring(err))
   if feature.errors >= 5 then
    task.defer(function()
     setFeature(feature, false)
     notify("error", feature.name, "Switched off after repeated errors")
    end)
   end
  end
 end
end

local function listen(feature, signal, fn, bucket)
 local connection = signal:Connect(guarded(feature, fn))
 local list = bucket or feature.conns
 list[#list + 1] = connection
 return connection
end

setFeature = function(feature, state, silent)
 state = state and true or false
 if feature.on == state then return end
 if state then
  feature.on = true
  feature.errors = 0
  local ok, err = pcall(feature.start, feature)
  if not ok then
   feature.on = false
   disconnectAll(feature.conns)
   disconnectAll(feature.charConns)
   if feature.stop then pcall(feature.stop, feature) end
   warn("[ScriptBot " .. feature.name .. "] could not start: " .. tostring(err))
   notify("error", feature.name, "Could not start: " .. tostring(err))
   if feature.control and not silent then pcall(function() feature.control:Set(false) end) end
  end
 else
  feature.on = false
  disconnectAll(feature.conns)
  disconnectAll(feature.charConns)
  if feature.usesTravel and cancelTravel then cancelTravel() end
  if feature.stop then
   local ok, err = pcall(feature.stop, feature)
   if not ok then warn("[ScriptBot " .. feature.name .. "] cleanup problem: " .. tostring(err)) end
  end
  if feature.control and not silent then pcall(function() feature.control:Set(false) end) end
 end
end

local function getHumanoid()
 local char = LocalPlayer.Character
 return char and char:FindFirstChildOfClass("Humanoid") or nil
end
local function getRoot()
 local char = LocalPlayer.Character
 if not char then return nil end
 return char:FindFirstChild("HumanoidRootPart") or char.PrimaryPart
end
local function isTeammate(player)
 return LocalPlayer.Team ~= nil and player.Team == LocalPlayer.Team
end
local function randomName(prefix)
 return prefix .. tostring(math.random(100000, 999999))
end

-- Runs feature.attach(feature, char, humanoid, root) for the current character and after each respawn.
local function bindCharacter(feature)
 local function attach(char)
  task.spawn(function()
   local hum = char:WaitForChild("Humanoid", 10)
   local root = char:WaitForChild("HumanoidRootPart", 10)
   if not (alive and feature.on) or LocalPlayer.Character ~= char or not hum then return end
   disconnectAll(feature.charConns)
   local ok, err = pcall(feature.attach, feature, char, hum, root)
   if not ok then warn("[ScriptBot " .. feature.name .. "] " .. tostring(err)) end
  end)
 end
 feature.conns[#feature.conns + 1] = LocalPlayer.CharacterAdded:Connect(attach)
 if LocalPlayer.Character then attach(LocalPlayer.Character) end
end

local function teleportRootTo(position)
 local root = getRoot()
 if not root then return false end
 root.CFrame = CFrame.new(position + Vector3.new(0, 3, 0))
 return true
end

-- Travel: a jump to a far position is reverted (or flagged) by servers that check where a body
-- may be, so the default is to glide along the map's walkable path in small steps, the way a
-- player's own movement looks to the server. PathfindingService gives the waypoints (a straight
-- line of the same small steps when there is no path); each frame moves at most travelSpeed * dt
-- with dt capped at 1/30 s. The glide gives up when it stops getting closer. "Teleport instead of
-- gliding" restores the old jump.
local travel = {conn = nil, goal = nil, points = nil, index = 1, best = math.huge, since = 0, done = nil}
cancelTravel = function()
 if travel.conn then pcall(function() travel.conn:Disconnect() end) end
 travel.conn, travel.goal, travel.points, travel.done = nil, nil, nil, nil
end
local function travelStep(dt)
 local root = getRoot()
 if not (root and travel.goal and travel.points) then cancelTravel() return end
 local point = travel.points[travel.index]
 local function finish(arrived)
  local done = travel.done
  cancelTravel()
  if done then done(arrived) end
 end
 if not point then finish(true) return end
 local remaining = (travel.goal - root.Position).Magnitude
 if remaining < travel.best - 0.5 then
  travel.best, travel.since = remaining, os.clock()
 elseif os.clock() - travel.since > 1.5 then
  finish(false)
  return
 end
 local target = point + Vector3.new(0, 3, 0)
 local delta = target - root.Position
 if delta.Magnitude < 0.5 then
  travel.index = travel.index + 1
  return
 end
 local step = math.min(delta.Magnitude, opts.travelSpeed * math.min(dt, 1 / 30))
 local nextPosition = root.Position + delta.Unit * step
 local flat = Vector3.new(delta.X, 0, delta.Z)
 root.CFrame = flat.Magnitude > 0.01 and CFrame.lookAt(nextPosition, nextPosition + flat) or CFrame.new(nextPosition)
 root.AssemblyLinearVelocity = Vector3.zero
end
local function travelTo(position, onDone)
 if opts.travelTeleport then
  local moved = teleportRootTo(position)
  if onDone then onDone(moved) end
  return moved
 end
 local root = getRoot()
 if not (root and RunService) then return false end
 cancelTravel()
 local points
 if PathfindingService then
  pcall(function()
   local path = PathfindingService:CreatePath({AgentRadius = 2, AgentHeight = 5, AgentCanJump = true})
   path:ComputeAsync(root.Position, position)
   if path.Status == Enum.PathStatus.Success then
    points = {}
    for _, waypoint in ipairs(path:GetWaypoints()) do points[#points + 1] = waypoint.Position end
   end
  end)
 end
 if not points or #points == 0 then points = {position} end
 travel.goal, travel.points, travel.done = position, points, onDone
 travel.index = (#points > 1) and 2 or 1
 travel.best, travel.since = math.huge, os.clock()
 travel.conn = RunService.Heartbeat:Connect(function(dt)
  local ok, err = pcall(travelStep, dt)
  if not ok then
   warn("[ScriptBot] travel stopped: " .. tostring(err))
   cancelTravel()
  end
 end)
 return true
end

local function findPlayer(text)
 text = tostring(text or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
 if text == "" then return nil end
 local prefix, partial
 for _, player in ipairs(Players:GetPlayers()) do
  if player ~= LocalPlayer then
   local name, display = player.Name:lower(), player.DisplayName:lower()
   if name == text or display == text then return player end
   if not prefix and (name:sub(1, #text) == text or display:sub(1, #text) == text) then prefix = player end
   if not partial and (name:find(text, 1, true) or display:find(text, 1, true)) then partial = player end
  end
 end
 return prefix or partial
end

-- ============================== Movement ==============================
F.speed = newFeature("Walk speed", function(f) bindCharacter(f) end, function(f)
 local saved = f.saved
 f.saved, f.apply = nil, nil
 if saved and saved.hum.Parent then saved.hum.WalkSpeed = saved.value end
end)
F.speed.attach = function(f, char, hum)
 f.saved = {hum = hum, value = hum.WalkSpeed}
 f.apply = function()
  if f.on and hum.Parent and hum.WalkSpeed ~= opts.walkSpeed then hum.WalkSpeed = opts.walkSpeed end
 end
 f.apply()
 listen(f, hum:GetPropertyChangedSignal("WalkSpeed"), f.apply, f.charConns)
end

local function jumpTarget(hum)
 if hum.UseJumpPower then return opts.jumpPower end
 return opts.jumpPower * 0.144
end
F.jump = newFeature("Jump power", function(f) bindCharacter(f) end, function(f)
 local saved = f.saved
 f.saved, f.apply = nil, nil
 if saved and saved.hum.Parent then
  saved.hum.UseJumpPower = saved.use
  if saved.use then saved.hum.JumpPower = saved.power else saved.hum.JumpHeight = saved.height end
 end
end)
F.jump.attach = function(f, char, hum)
 f.saved = {hum = hum, use = hum.UseJumpPower, power = hum.JumpPower, height = hum.JumpHeight}
 f.apply = function()
  if not (f.on and hum.Parent) then return end
  local target = jumpTarget(hum)
  if hum.UseJumpPower then
   if math.abs(hum.JumpPower - target) > 0.01 then hum.JumpPower = target end
  elseif math.abs(hum.JumpHeight - target) > 0.01 then
   hum.JumpHeight = target
  end
 end
 f.apply()
 listen(f, hum:GetPropertyChangedSignal("JumpPower"), f.apply, f.charConns)
 listen(f, hum:GetPropertyChangedSignal("JumpHeight"), f.apply, f.charConns)
 listen(f, hum:GetPropertyChangedSignal("UseJumpPower"), f.apply, f.charConns)
end

F.fly = newFeature("Fly", function(f)
 bindCharacter(f)
 listen(f, RunService.Heartbeat, function() f.step() end)
end, function(f)
 for _, name in ipairs({"lv", "ao", "att"}) do
  if f[name] then pcall(function() f[name]:Destroy() end) f[name] = nil end
 end
 if f.hum and f.hum.Parent and f.savedPlatform ~= nil then f.hum.PlatformStand = f.savedPlatform end
 f.hum, f.root, f.savedPlatform = nil, nil, nil
end)
F.fly.attach = function(f, char, hum, root)
 if not root then error("character has no root part to fly with") end
 for _, name in ipairs({"lv", "ao", "att"}) do
  if f[name] then pcall(function() f[name]:Destroy() end) f[name] = nil end
 end
 f.hum, f.root = hum, root
 f.savedPlatform = hum.PlatformStand
 local att = Instance.new("Attachment")
 att.Name = "UT_FlyAttachment"
 att.Parent = root
 local lv = Instance.new("LinearVelocity")
 lv.Name = "UT_FlyVelocity"
 lv.Attachment0 = att
 lv.MaxForce = math.huge
 lv.VelocityConstraintMode = Enum.VelocityConstraintMode.Vector
 lv.RelativeTo = Enum.ActuatorRelativeTo.World
 lv.VectorVelocity = Vector3.new(0, 0, 0)
 lv.Parent = root
 local ao = Instance.new("AlignOrientation")
 ao.Name = "UT_FlyOrientation"
 ao.Mode = Enum.OrientationAlignmentMode.OneAttachment
 ao.Attachment0 = att
 ao.MaxTorque = math.huge
 ao.Responsiveness = 50
 ao.CFrame = root.CFrame
 ao.Parent = root
 f.att, f.lv, f.ao = att, lv, ao
 hum.PlatformStand = true
end
F.fly.step = function()
 local f = F.fly
 local cam = Workspace.CurrentCamera
 if not (cam and f.lv and f.hum and f.root and f.root.Parent and f.lv.Parent) then return end
 local move = f.hum.MoveDirection
 local look, right = cam.CFrame.LookVector, cam.CFrame.RightVector
 local flatLook = Vector3.new(look.X, 0, look.Z)
 local flatRight = Vector3.new(right.X, 0, right.Z)
 local heading = Vector3.new(0, 0, -1)
 if flatLook.Magnitude > 0.001 then flatLook = flatLook.Unit heading = flatLook else flatLook = Vector3.new(0, 0, 0) end
 if flatRight.Magnitude > 0.001 then flatRight = flatRight.Unit else flatRight = Vector3.new(0, 0, 0) end
 local dir = look * move:Dot(flatLook) + right * move:Dot(flatRight)
 local vertical = 0
 if UserInputService:IsKeyDown(Enum.KeyCode.Space) or UserInputService:IsKeyDown(Enum.KeyCode.E) then vertical = vertical + 1 end
 if UserInputService:IsKeyDown(Enum.KeyCode.LeftShift) or UserInputService:IsKeyDown(Enum.KeyCode.Q) then vertical = vertical - 1 end
 dir = dir + Vector3.new(0, vertical, 0)
 if dir.Magnitude > 1 then dir = dir.Unit end
 f.lv.VectorVelocity = dir * opts.flySpeed
 f.ao.CFrame = CFrame.new(f.root.Position, f.root.Position + heading)
end

F.noclip = newFeature("Noclip", function(f)
 f.saved = setmetatable({}, {__mode = "k"})
 listen(f, RunService.Stepped, function()
  local char = LocalPlayer.Character
  if not char then return end
  for _, part in ipairs(char:GetDescendants()) do
   if part:IsA("BasePart") then
    if f.saved[part] == nil then f.saved[part] = part.CanCollide end
    if part.CanCollide then part.CanCollide = false end
   end
  end
 end)
end, function(f)
 if f.saved then
  for part, value in pairs(f.saved) do
   if part.Parent then pcall(function() part.CanCollide = value end) end
  end
 end
 f.saved = nil
end)

F.infjump = newFeature("Infinite jump", function(f)
 listen(f, UserInputService.JumpRequest, function()
  local hum = getHumanoid()
  if hum and hum:GetState() ~= Enum.HumanoidStateType.Dead then hum:ChangeState(Enum.HumanoidStateType.Jumping) end
 end)
end)

F.gravity = newFeature("Gravity", function(f)
 f.saved = Workspace.Gravity
 f.apply = function() if f.on and Workspace.Gravity ~= opts.gravity then Workspace.Gravity = opts.gravity end end
 f.apply()
 listen(f, Workspace:GetPropertyChangedSignal("Gravity"), f.apply)
end, function(f)
 if f.saved ~= nil then Workspace.Gravity = f.saved end
 f.saved, f.apply = nil, nil
end)

F.clicktp = newFeature("Click teleport", function(f)
 local mouse = LocalPlayer:GetMouse()
 listen(f, UserInputService.InputBegan, function(input, processed)
  if processed then return end
  if input.UserInputType == Enum.UserInputType.MouseButton1 and UserInputService:IsKeyDown(Enum.KeyCode.LeftControl) then
   local hit = mouse.Hit
   if hit then teleportRootTo(hit.Position) end
  end
 end)
 local okTap, tapSignal = pcall(function() return UserInputService.TouchTapInWorld end)
 if okTap and tapSignal then
  listen(f, tapSignal, function(position, processed)
   if processed then return end
   local cam = Workspace.CurrentCamera
   if not cam then return end
   local ray = cam:ViewportPointToRay(position.X, position.Y)
   local params = RaycastParams.new()
   params.FilterType = Enum.RaycastFilterType.Exclude
   params.FilterDescendantsInstances = {LocalPlayer.Character or cam}
   local result = Workspace:Raycast(ray.Origin, ray.Direction * 2000, params)
   if result then teleportRootTo(result.Position) end
  end)
 end
end)

-- ============================== Visuals ==============================
local espFolder
local espEntries = {}
local function espParent()
 if espFolder and espFolder.Parent then return espFolder end
 local folder = Instance.new("Folder")
 folder.Name = randomName("UT_")
 local parent
 if type(gethui) == "function" then
  local ok, hui = pcall(gethui)
  if ok then parent = hui end
 end
 parent = parent or CoreGui
 pcall(function() folder.Parent = parent end)
 if folder.Parent == nil then
  pcall(function() folder.Parent = LocalPlayer:FindFirstChildOfClass("PlayerGui") end)
 end
 if folder.Parent == nil then return nil end
 espFolder = folder
 return folder
end
local function removeEntry(player)
 local entry = espEntries[player]
 espEntries[player] = nil
 if entry then
  pcall(function() entry.hl:Destroy() end)
  pcall(function() entry.gui:Destroy() end)
 end
end
local function makeEntry(char, part, folder)
 local hl = Instance.new("Highlight")
 hl.Name = "UT_Highlight"
 hl.FillTransparency = 0.75
 hl.OutlineTransparency = 0
 hl.DepthMode = Enum.HighlightDepthMode.AlwaysOnTop
 hl.Adornee = char
 hl.Parent = folder
 local gui = Instance.new("BillboardGui")
 gui.Name = "UT_Tag"
 gui.AlwaysOnTop = true
 gui.Size = UDim2.new(0, 170, 0, 36)
 gui.StudsOffset = Vector3.new(0, 3, 0)
 gui.Adornee = char:FindFirstChild("Head") or part
 gui.Parent = folder
 local label = Instance.new("TextLabel")
 label.BackgroundTransparency = 1
 label.Size = UDim2.new(1, 0, 1, 0)
 label.Font = Enum.Font.GothamBold
 label.TextSize = 13
 label.TextStrokeTransparency = 0.4
 label.Parent = gui
 return {char = char, hl = hl, gui = gui, label = label}
end
local function updateEsp()
 local folder = espParent()
 if not folder then return end
 local cam = Workspace.CurrentCamera
 local myRoot = getRoot()
 local origin = myRoot and myRoot.Position or (cam and cam.CFrame.Position)
 local shown = {}
 for _, player in ipairs(Players:GetPlayers()) do
  if player ~= LocalPlayer then
   local char = player.Character
   local hum = char and char:FindFirstChildOfClass("Humanoid")
   local part = char and (char:FindFirstChild("HumanoidRootPart") or char.PrimaryPart)
   local mate = isTeammate(player)
   local dist = (origin and part) and (part.Position - origin).Magnitude or math.huge
   if hum and part and hum.Health > 0 and dist <= opts.espDistance and not (mate and opts.espHideTeam) then
    shown[#shown + 1] = {player = player, char = char, hum = hum, part = part, dist = dist, mate = mate}
   else
    removeEntry(player)
   end
  end
 end
 for player in pairs(espEntries) do
  if player.Parent == nil then removeEntry(player) end
 end
 table.sort(shown, function(a, b) return a.dist < b.dist end)
 for index, item in ipairs(shown) do
  if index > 30 then
   removeEntry(item.player) -- Roblox renders at most 31 Highlights at once; keep the nearest ones
  else
   local entry = espEntries[item.player]
   if entry and entry.char ~= item.char then removeEntry(item.player) entry = nil end
   if not entry then
    entry = makeEntry(item.char, item.part, folder)
    espEntries[item.player] = entry
   end
   local color = item.mate and item.player.TeamColor.Color or ENEMY_COLOR
   entry.hl.FillColor = color
   entry.hl.OutlineColor = color
   entry.label.TextColor3 = color
   local lines = {}
   if opts.espNames then lines[#lines + 1] = item.player.DisplayName end
   local info = {}
   if opts.espHealth then info[#info + 1] = string.format("%d HP", math.floor(item.hum.Health + 0.5)) end
   if opts.espRange then info[#info + 1] = string.format("%dm", math.floor(item.dist + 0.5)) end
   if #info > 0 then lines[#lines + 1] = table.concat(info, " | ") end
   entry.label.Text = table.concat(lines, "\n")
  end
 end
end
F.esp = newFeature("Player ESP", function(f)
 if not espParent() then error("no place to parent ESP objects") end
 local elapsed = 1
 listen(f, RunService.Heartbeat, function(dt)
  elapsed = elapsed + dt
  if elapsed >= 0.2 then
   elapsed = 0
   updateEsp()
  end
 end)
 listen(f, Players.PlayerRemoving, function(player) removeEntry(player) end)
end, function(f)
 for player in pairs(espEntries) do removeEntry(player) end
 if espFolder then pcall(function() espFolder:Destroy() end) espFolder = nil end
end)

F.fullbright = newFeature("Fullbright", function(f)
 local saved = {}
 for _, key in ipairs({"Brightness", "ClockTime", "FogEnd", "GlobalShadows", "Ambient", "OutdoorAmbient"}) do
  saved[key] = Lighting[key]
 end
 f.saved = saved
 local elapsed = 1
 listen(f, RunService.Heartbeat, function(dt)
  elapsed = elapsed + dt
  if elapsed < 0.5 then return end
  elapsed = 0
  Lighting.Brightness = 2
  Lighting.ClockTime = 14
  Lighting.FogEnd = 1000000
  Lighting.GlobalShadows = false
  Lighting.Ambient = Color3.fromRGB(178, 178, 178)
  Lighting.OutdoorAmbient = Color3.fromRGB(178, 178, 178)
 end)
end, function(f)
 if f.saved then
  for key, value in pairs(f.saved) do pcall(function() Lighting[key] = value end) end
 end
 f.saved = nil
end)

F.fov = newFeature("Field of view", function(f)
 local cam = Workspace.CurrentCamera
 if not cam then error("no camera") end
 f.saved = cam.FieldOfView
 f.bindName = randomName("UT_Fov_")
 RunService:BindToRenderStep(f.bindName, Enum.RenderPriority.Camera.Value + 2, guarded(f, function()
  local current = Workspace.CurrentCamera
  if current and current.FieldOfView ~= opts.fov then current.FieldOfView = opts.fov end
 end))
end, function(f)
 if f.bindName then pcall(function() RunService:UnbindFromRenderStep(f.bindName) end) end
 local cam = Workspace.CurrentCamera
 if cam and f.saved then cam.FieldOfView = f.saved end
 f.bindName, f.saved = nil, nil
end)

F.zoom = newFeature("Camera zoom unlock", function(f)
 f.saved = {max = LocalPlayer.CameraMaxZoomDistance, min = LocalPlayer.CameraMinZoomDistance, mode = LocalPlayer.CameraMode}
 LocalPlayer.CameraMaxZoomDistance = 10000
 LocalPlayer.CameraMinZoomDistance = 0
 LocalPlayer.CameraMode = Enum.CameraMode.Classic
end, function(f)
 if f.saved then
  LocalPlayer.CameraMaxZoomDistance = f.saved.max
  LocalPlayer.CameraMinZoomDistance = f.saved.min
  LocalPlayer.CameraMode = f.saved.mode
 end
 f.saved = nil
end)

-- ============================== Combat ==============================
local function findAimPart(char)
 local want = opts.aimPart
 if want == "Torso" then return char:FindFirstChild("UpperTorso") or char:FindFirstChild("Torso") or char:FindFirstChild("HumanoidRootPart") end
 return char:FindFirstChild(want) or char:FindFirstChild("HumanoidRootPart")
end
local function lineOfSight(cam, part, char)
 local params = RaycastParams.new()
 params.FilterType = Enum.RaycastFilterType.Exclude
 local ignore = {cam}
 if LocalPlayer.Character then ignore[#ignore + 1] = LocalPlayer.Character end
 params.FilterDescendantsInstances = ignore
 local origin = cam.CFrame.Position
 local result = Workspace:Raycast(origin, part.Position - origin, params)
 return result == nil or result.Instance:IsDescendantOf(char)
end
local function aimHeld()
 if opts.aimMode == "Always on" then return true end
 return UserInputService:IsMouseButtonPressed(Enum.UserInputType.MouseButton2)
end
local function aimStep(f)
 local cam = Workspace.CurrentCamera
 if not cam then return end
 local center
 if UserInputService.TouchEnabled and not UserInputService.MouseEnabled then
  center = Vector2.new(cam.ViewportSize.X / 2, cam.ViewportSize.Y / 2)
 else
  center = UserInputService:GetMouseLocation()
 end
 if f.circle then
  f.circle.Position = center
  f.circle.Radius = opts.aimFov
  f.circle.Visible = true
 end
 if not aimHeld() then return end
 local bestPart, bestDist
 for _, player in ipairs(Players:GetPlayers()) do
  if player ~= LocalPlayer and not (opts.aimTeamCheck and isTeammate(player)) then
   local char = player.Character
   local hum = char and char:FindFirstChildOfClass("Humanoid")
   local part = char and findAimPart(char)
   if hum and part and hum.Health > 0 then
    local screen, onScreen = cam:WorldToViewportPoint(part.Position)
    if onScreen and screen.Z > 0 then
     local dist = (Vector2.new(screen.X, screen.Y) - center).Magnitude
     if dist <= opts.aimFov and (bestDist == nil or dist < bestDist)
        and (not opts.aimWallCheck or lineOfSight(cam, part, char)) then
      bestPart, bestDist = part, dist
     end
    end
   end
  end
 end
 if bestPart then
  local goal = CFrame.new(cam.CFrame.Position, bestPart.Position)
  cam.CFrame = cam.CFrame:Lerp(goal, 1 / math.max(1, opts.aimSmooth))
 end
end
F.aim = newFeature("Aim assist", function(f)
 if type(Drawing) == "table" and type(Drawing.new) == "function" then
  local ok, circle = pcall(function() return Drawing.new("Circle") end)
  if ok and circle then
   circle.Thickness = 1
   circle.NumSides = 64
   circle.Filled = false
   circle.Color = Color3.fromRGB(255, 255, 255)
   circle.Visible = false
   f.circle = circle
  end
 end
 f.bindName = randomName("UT_Aim_")
 RunService:BindToRenderStep(f.bindName, Enum.RenderPriority.Camera.Value + 1, guarded(f, function() aimStep(f) end))
end, function(f)
 if f.bindName then pcall(function() RunService:UnbindFromRenderStep(f.bindName) end) end
 if f.circle then
  pcall(function() f.circle.Visible = false end)
  pcall(function() f.circle:Remove() end)
 end
 f.bindName, f.circle = nil, nil
end)

-- ============================== Utility ==============================
F.antiafk = newFeature("Anti-AFK", function(f)
 if not VirtualUser then error("VirtualUser service is unavailable") end
 listen(f, LocalPlayer.Idled, function()
  VirtualUser:CaptureController()
  VirtualUser:ClickButton2(Vector2.new(0, 0))
 end)
end)

F.lowgfx = newFeature("Low graphics", function(f)
 local ok, rendering = pcall(function() return settings().Rendering end)
 if not ok or not rendering then error("rendering settings are not reachable") end
 f.rendering = rendering
 f.saved = rendering.QualityLevel
 rendering.QualityLevel = Enum.QualityLevel.Level01
end, function(f)
 if f.rendering and f.saved ~= nil then pcall(function() f.rendering.QualityLevel = f.saved end) end
 f.rendering, f.saved = nil, nil
end)

local spectating = false
local function stopSpectating()
 if not spectating then return end
 spectating = false
 local cam = Workspace.CurrentCamera
 local hum = getHumanoid()
 if cam and hum then cam.CameraSubject = hum end
end
local function targetFromInput(control)
 local text = ""
 local ok, value = pcall(function() return control:Get() end)
 if ok and type(value) == "string" then text = value end
 if text == "" then text = opts.targetName end
 return findPlayer(text), text
end
local function copyText(label, text)
 if type(setclipboard) == "function" then
  local ok = pcall(setclipboard, text)
  if ok then notify("success", label, "Copied to clipboard") return end
 end
 notify("info", label, text)
end
local function hopServer()
 local url = "https://games.roblox.com/v1/games/" .. tostring(game.PlaceId) .. "/servers/Public?sortOrder=Asc&limit=100"
 local ok, body = pcall(function() return game:HttpGet(url) end)
 if not ok then notify("error", "Server hop", "Server list request failed: " .. tostring(body)) return end
 local okJson, data = pcall(function() return HttpService:JSONDecode(body) end)
 if not okJson or type(data) ~= "table" or type(data.data) ~= "table" then
  notify("error", "Server hop", "Server list could not be read")
  return
 end
 local candidates = {}
 for _, server in ipairs(data.data) do
  if type(server) == "table" and server.id ~= game.JobId
     and type(server.playing) == "number" and type(server.maxPlayers) == "number"
     and server.playing < server.maxPlayers - 1 then
   candidates[#candidates + 1] = server
  end
 end
 if #candidates == 0 then notify("warning", "Server hop", "No other public server with free slots was returned") return end
 local pick = candidates[math.random(1, #candidates)]
 local okTeleport, err = pcall(function() TeleportService:TeleportToPlaceInstance(game.PlaceId, pick.id, LocalPlayer) end)
 if not okTeleport then notify("error", "Server hop", tostring(err)) end
end

-- ============================== Automation ==============================
-- Game-agnostic: these trigger the game's OWN client-side interaction points (ProximityPrompt,
-- ClickDetector, touch pickups) the way a player would, so no remote name or argument is guessed.
local RISKY_WORDS = {"robux", "gamepass", "game pass", "premium", "vip", "donat"}
opts.keywords, opts.autoRange, opts.autoInterval = {}, 15, 0.3

local function interactionPart(inst)
 local parent = inst.Parent
 if not parent then return nil end
 if parent:IsA("BasePart") then return parent end
 if parent:IsA("Attachment") and parent.Parent and parent.Parent:IsA("BasePart") then return parent.Parent end
 if parent:IsA("Model") then return parent.PrimaryPart end
 return nil
end
local function labelOf(inst)
 local bits = {inst.Name}
 local parent = inst.Parent
 if parent then
  bits[#bits + 1] = parent.Name
  if parent.Parent then bits[#bits + 1] = parent.Parent.Name end
 end
 if inst:IsA("ProximityPrompt") then bits[#bits + 1] = inst.ActionText bits[#bits + 1] = inst.ObjectText end
 return table.concat(bits, " "):lower()
end
local function wanted(inst)
 local text = labelOf(inst)
 for _, word in ipairs(RISKY_WORDS) do
  if text:find(word, 1, true) then return false end
 end
 if #opts.keywords == 0 then return true end
 for _, word in ipairs(opts.keywords) do
  if text:find(word, 1, true) then return true end
 end
 return false
end
local function setKeywords(text)
 local list = {}
 for raw in tostring(text or ""):gmatch("[^,]+") do
  local word = raw:lower():gsub("^%s+", ""):gsub("%s+$", "")
  if word ~= "" and #list < 12 then list[#list + 1] = word end
 end
 opts.keywords = list
end
-- Keeps f.items filled with every live instance of className under Workspace (initial scan in
-- slices so a huge map does not freeze the client, then DescendantAdded).
local function trackClass(f, className)
 f.items = {}
 local function consider(d)
  if d:IsA(className) then f.items[#f.items + 1] = d end
 end
 task.spawn(function()
  local count = 0
  for _, d in ipairs(Workspace:GetDescendants()) do
   if not (alive and f.on) then return end
   consider(d)
   count = count + 1
   if count % 3000 == 0 then task.wait() end
  end
 end)
 listen(f, Workspace.DescendantAdded, consider)
end
-- Calls action(inst, part, distance) for each live, wanted item within range; prunes dead ones.
local function eachNearby(f, action)
 local root = getRoot()
 if not root then return end
 local items, kept = f.items, {}
 for _, inst in ipairs(items) do
  if inst.Parent then
   kept[#kept + 1] = inst
   local part = interactionPart(inst)
   if part and wanted(inst) then
    local dist = (part.Position - root.Position).Magnitude
    if dist <= opts.autoRange then action(inst, part, dist) end
   end
  end
 end
 f.items = kept
end
local function onInterval(f, fn)
 local elapsed = 0
 listen(f, RunService.Heartbeat, function(dt)
  elapsed = elapsed + dt
  if elapsed >= opts.autoInterval then
   elapsed = 0
   fn()
  end
 end)
end

F.autoprompt = newFeature("Auto prompts", function(f)
 if type(fireproximityprompt) ~= "function" then error("this executor has no fireproximityprompt") end
 trackClass(f, "ProximityPrompt")
 onInterval(f, function()
  eachNearby(f, function(prompt)
   if prompt.Enabled then fireproximityprompt(prompt) end
  end)
 end)
end, function(f) f.items = nil end)

F.instant = newFeature("Instant prompts", function(f)
 f.saved = setmetatable({}, {__mode = "k"})
 trackClass(f, "ProximityPrompt")
 onInterval(f, function()
  for _, prompt in ipairs(f.items) do
   if prompt.Parent and prompt.HoldDuration ~= 0 and wanted(prompt) then
    if f.saved[prompt] == nil then f.saved[prompt] = prompt.HoldDuration end
    prompt.HoldDuration = 0
   end
  end
 end)
end, function(f)
 if f.saved then
  for prompt, value in pairs(f.saved) do
   if prompt.Parent then pcall(function() prompt.HoldDuration = value end) end
  end
 end
 f.saved, f.items = nil, nil
end)

F.autoclick = newFeature("Auto click detectors", function(f)
 if type(fireclickdetector) ~= "function" then error("this executor has no fireclickdetector") end
 trackClass(f, "ClickDetector")
 onInterval(f, function()
  eachNearby(f, function(detector) fireclickdetector(detector) end)
 end)
end, function(f) f.items = nil end)

F.autotouch = newFeature("Auto touch pickups", function(f)
 if type(firetouchinterest) ~= "function" then error("this executor has no firetouchinterest") end
 trackClass(f, "TouchTransmitter")
 onInterval(f, function()
  local root = getRoot()
  if not root then return end
  eachNearby(f, function(transmitter, part)
   firetouchinterest(root, part, 0)
   task.delay(0.05, function() pcall(firetouchinterest, root, part, 1) end)
  end)
 end)
end, function(f) f.items = nil end)

-- Walks the character to the nearest wanted prompt/click target when nothing is in range.
F.seek = newFeature("Go to nearest target", function(f)
 f.prompts, f.clicks = {}, {}
 f.skipUntil = {} -- a target the glide could not reach is left alone for a while
 local function consider(d)
  if d:IsA("ProximityPrompt") then f.prompts[#f.prompts + 1] = d
  elseif d:IsA("ClickDetector") then f.clicks[#f.clicks + 1] = d end
 end
 task.spawn(function()
  local count = 0
  for _, d in ipairs(Workspace:GetDescendants()) do
   if not (alive and f.on) then return end
   consider(d)
   count = count + 1
   if count % 3000 == 0 then task.wait() end
  end
 end)
 listen(f, Workspace.DescendantAdded, consider)
 local elapsed = 0
 listen(f, RunService.Heartbeat, function(dt)
  elapsed = elapsed + dt
  if elapsed < 1 then return end
  elapsed = 0
  local root = getRoot()
  if not root or travel.goal then return end
  local best, bestDist
  for _, list in ipairs({f.prompts, f.clicks}) do
   for _, inst in ipairs(list) do
    local part = inst.Parent and interactionPart(inst)
    if part and wanted(inst) and not (inst:IsA("ProximityPrompt") and not inst.Enabled)
     and (f.skipUntil[part] or 0) < os.clock() then
     local dist = (part.Position - root.Position).Magnitude
     if dist <= opts.autoRange then return end -- something is already in reach
     if bestDist == nil or dist < bestDist then best, bestDist = part, dist end
    end
   end
  end
  if best and bestDist <= 2000 then
   travelTo(best.Position, function(arrived)
    if not arrived then f.skipUntil[best] = os.clock() + 30 end
   end)
  end
 end)
end, function(f) f.prompts, f.clicks, f.skipUntil = nil, nil, nil end)
F.seek.usesTravel = true

__LEARNED_ENGINE__
-- ============================== Interface ==============================
local function loadLibrary()
 local sources = {}
 if env.BridgeURL then sources[#sources + 1] = tostring(env.BridgeURL) .. "/snowy.luau" end
 sources[#sources + 1] = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
 sources[#sources + 1] = "https://cdn.jsdelivr.net/gh/0x1s2s/Snowy-Ui-Library@main/SnowyUi"
 for _, url in ipairs(sources) do
  local okGet, body = pcall(function() return game:HttpGet(url) end)
  if okGet and type(body) == "string" and #body > 0 then
   local okRun, lib = pcall(function() return loadstring(body)() end)
   if okRun and type(lib) == "table" and type(lib.Window) == "function" then return lib end
  end
 end
 return nil
end

unload = function()
 if not alive then return end
 alive = false
 stopSpectating()
 cancelTravel()
 for i = #features, 1, -1 do setFeature(features[i], false, true) end
 if win and win.Destroy then pcall(function() win:Destroy() end) end
 if env.SnowyStudiosUnload == unload then env.SnowyStudiosUnload = nil end
end
getgenv().SnowyStudiosUnload = unload

local built, buildError = pcall(function()
 local lib = loadLibrary()
 assert(lib, "Snowy UI library could not be loaded from any source")
 win = lib:Window({Subtitle = GAME_NAME, Keybind = Enum.KeyCode.RightControl,
  Width = 720, Height = 600, MinHeight = 340, MaxHeight = 700})

 __LEARNED_UI__

 local moveTab = win:Tab({Name = "Movement", Icon = "footprints", Description = "Speed, jump, fly, noclip"})
 local walk = moveTab:Section({Title = "Speed and jumping", Column = 1})
 F.speed.control = walk:Toggle({Text = "Walk speed", Default = false, Flag = "UT_WalkSpeed",
  Callback = function(v) setFeature(F.speed, v) end})
 walk:Slider({Text = "Walk speed value", Min = 16, Max = 300, Default = opts.walkSpeed, Decimals = 0, Suffix = "", Flag = "UT_WalkSpeedValue",
  Callback = function(v) opts.walkSpeed = v if F.speed.apply then F.speed.apply() end end})
 F.jump.control = walk:Toggle({Text = "Jump power", Default = false, Flag = "UT_JumpPower",
  Callback = function(v) setFeature(F.jump, v) end})
 walk:Slider({Text = "Jump power value", Min = 50, Max = 400, Default = opts.jumpPower, Decimals = 0, Suffix = "", Flag = "UT_JumpPowerValue",
  Callback = function(v) opts.jumpPower = v if F.jump.apply then F.jump.apply() end end})
 F.infjump.control = walk:Toggle({Text = "Infinite jump", Default = false, Flag = "UT_InfiniteJump",
  Callback = function(v) setFeature(F.infjump, v) end})
 F.gravity.control = walk:Toggle({Text = "Custom gravity", Default = false, Flag = "UT_Gravity",
  Callback = function(v) setFeature(F.gravity, v) end})
 walk:Slider({Text = "Gravity value", Min = 0, Max = 300, Default = opts.gravity, Decimals = 0, Suffix = "", Flag = "UT_GravityValue",
  Callback = function(v) opts.gravity = v if F.gravity.apply then F.gravity.apply() end end})
 local air = moveTab:Section({Title = "Flight and collision", Column = 1})
 F.fly.control = air:Toggle({Text = "Fly (move stick/WASD, Space/E up, Shift/Q down; camera pitch steers)", Default = false, Flag = "UT_Fly",
  Callback = function(v) setFeature(F.fly, v) end})
 air:Slider({Text = "Fly speed", Min = 10, Max = 300, Default = opts.flySpeed, Decimals = 0, Suffix = "", Flag = "UT_FlySpeed",
  Callback = function(v) opts.flySpeed = v end})
 F.noclip.control = air:Toggle({Text = "Noclip", Default = false, Flag = "UT_Noclip",
  Callback = function(v) setFeature(F.noclip, v) end})
 F.clicktp.control = air:Toggle({Text = "Click teleport (Ctrl+Click or tap in world)", Default = false, Flag = "UT_ClickTeleport",
  Callback = function(v) setFeature(F.clicktp, v) end})

 local visTab = win:Tab({Name = "Visuals", Icon = "eye", Description = "ESP, lighting, camera"})
 local esp = visTab:Section({Title = "Player ESP", Column = 1})
 F.esp.control = esp:Toggle({Text = "Player ESP", Default = false, Flag = "UT_Esp",
  Callback = function(v) setFeature(F.esp, v) end})
 esp:Slider({Text = "ESP max distance", Min = 100, Max = 5000, Default = opts.espDistance, Decimals = 0, Suffix = " studs", Flag = "UT_EspDistance",
  Callback = function(v) opts.espDistance = v end})
 esp:Toggle({Text = "ESP show names", Default = opts.espNames, Flag = "UT_EspNames",
  Callback = function(v) opts.espNames = v end})
 esp:Toggle({Text = "ESP show health", Default = opts.espHealth, Flag = "UT_EspHealth",
  Callback = function(v) opts.espHealth = v end})
 esp:Toggle({Text = "ESP show distance", Default = opts.espRange, Flag = "UT_EspRange",
  Callback = function(v) opts.espRange = v end})
 esp:Toggle({Text = "ESP hide teammates", Default = opts.espHideTeam, Flag = "UT_EspHideTeam",
  Callback = function(v) opts.espHideTeam = v end})
 local view = visTab:Section({Title = "World and camera", Column = 1})
 F.fullbright.control = view:Toggle({Text = "Fullbright", Default = false, Flag = "UT_Fullbright",
  Callback = function(v) setFeature(F.fullbright, v) end})
 F.fov.control = view:Toggle({Text = "Custom field of view", Default = false, Flag = "UT_Fov",
  Callback = function(v) setFeature(F.fov, v) end})
 view:Slider({Text = "Field of view value", Min = 30, Max = 120, Default = opts.fov, Decimals = 0, Suffix = " deg", Flag = "UT_FovValue",
  Callback = function(v) opts.fov = v end})
 F.zoom.control = view:Toggle({Text = "Camera zoom unlock", Default = false, Flag = "UT_Zoom",
  Callback = function(v) setFeature(F.zoom, v) end})

 local combatTab = win:Tab({Name = "Combat", Icon = "crosshair", Description = "Aim assist with FOV limit and smoothing"})
 local aim = combatTab:Section({Title = "Aim assist (uncalibrated: tune smoothing per game)", Column = 1})
 F.aim.control = aim:Toggle({Text = "Aim assist", Default = false, Flag = "UT_Aim",
  Callback = function(v) setFeature(F.aim, v) end})
 aim:Dropdown({Text = "Aim activation", Options = {"Hold right mouse", "Always on"}, Default = opts.aimMode, Flag = "UT_AimMode",
  Callback = function(v) opts.aimMode = v end})
 aim:Dropdown({Text = "Aim at", Options = {"Head", "Torso", "HumanoidRootPart"}, Default = opts.aimPart, Flag = "UT_AimPart",
  Callback = function(v) opts.aimPart = v end})
 aim:Slider({Text = "Aim FOV radius", Min = 20, Max = 600, Default = opts.aimFov, Decimals = 0, Suffix = " px", Flag = "UT_AimFov",
  Callback = function(v) opts.aimFov = v end})
 aim:Slider({Text = "Aim smoothing (1 = instant)", Min = 1, Max = 30, Default = opts.aimSmooth, Decimals = 0, Suffix = "", Flag = "UT_AimSmooth",
  Callback = function(v) opts.aimSmooth = v end})
 aim:Toggle({Text = "Aim ignores teammates", Default = opts.aimTeamCheck, Flag = "UT_AimTeam",
  Callback = function(v) opts.aimTeamCheck = v end})
 aim:Toggle({Text = "Aim needs line of sight", Default = opts.aimWallCheck, Flag = "UT_AimWall",
  Callback = function(v) opts.aimWallCheck = v end})

 local autoTab = win:Tab({Name = "Automation", Icon = "zap", Description = "Auto interact, collect, sell via the game's own prompts"})
 local targets = autoTab:Section({Title = "Targets (blank keywords = everything in range)", Column = 1})
 targets:Input({Text = "Target keywords, comma separated (press Enter)", Placeholder = "coin, collect, sell, egg", Flag = "UT_Keywords",
  Callback = function(text) setKeywords(text) end})
 targets:Slider({Text = "Automation range", Min = 5, Max = 150, Default = opts.autoRange, Decimals = 0, Suffix = " studs", Flag = "UT_AutoRange",
  Callback = function(v) opts.autoRange = v end})
 targets:Slider({Text = "Travel speed", Min = 60, Max = 250, Default = opts.travelSpeed, Decimals = 0, Suffix = " studs/s", Flag = "UT_TravelSpeed",
  Callback = function(v) opts.travelSpeed = v end})
 targets:Toggle({Text = "Teleport instead of gliding (servers that check position revert it)", Default = false, Flag = "UT_TravelTeleport",
  Callback = function(v) opts.travelTeleport = v end})
 targets:Slider({Text = "Automation interval", Min = 0.1, Max = 3, Default = opts.autoInterval, Decimals = 1, Suffix = " s", Flag = "UT_AutoInterval",
  Callback = function(v) opts.autoInterval = v end})
 local auto = autoTab:Section({Title = "Automation (skips Robux, gamepass, premium, VIP prompts)", Column = 1})
 F.autoprompt.control = auto:Toggle({Text = "Auto prompts (collect, sell, open, claim)", Default = false, Flag = "UT_AutoPrompt",
  Callback = function(v) setFeature(F.autoprompt, v) end})
 F.instant.control = auto:Toggle({Text = "Instant prompts (no hold time)", Default = false, Flag = "UT_InstantPrompt",
  Callback = function(v) setFeature(F.instant, v) end})
 F.autoclick.control = auto:Toggle({Text = "Auto click detectors", Default = false, Flag = "UT_AutoClick",
  Callback = function(v) setFeature(F.autoclick, v) end})
 F.autotouch.control = auto:Toggle({Text = "Auto touch pickups", Default = false, Flag = "UT_AutoTouch",
  Callback = function(v) setFeature(F.autotouch, v) end})
 F.seek.control = auto:Toggle({Text = "Go to nearest target when none in range", Default = false, Flag = "UT_Seek",
  Callback = function(v) setFeature(F.seek, v) end})

 local utilTab = win:Tab({Name = "Utility", Icon = "wrench", Description = "Players, servers, safety"})
 local players = utilTab:Section({Title = "Players", Column = 1})
 local nameInput = players:Input({Text = "Player name (press Enter)", Placeholder = "name or display name", Flag = "UT_TargetName",
  Callback = function(text) opts.targetName = tostring(text or "") end})
 players:Button({Text = "Go to player", ButtonText = "Go", Callback = function()
  local target, text = targetFromInput(nameInput)
  local root = target and target.Character and target.Character:FindFirstChild("HumanoidRootPart")
  if not root then notify("warning", "Go to player", "No player with a character matches '" .. tostring(text) .. "'") return end
  if not teleportRootTo(root.Position) then notify("warning", "Go to player", "Your character is not ready") end
 end})
 players:Button({Text = "Spectate player", ButtonText = "Watch", Callback = function()
  local target, text = targetFromInput(nameInput)
  local hum = target and target.Character and target.Character:FindFirstChildOfClass("Humanoid")
  local cam = Workspace.CurrentCamera
  if not (hum and cam) then notify("warning", "Spectate", "No player with a character matches '" .. tostring(text) .. "'") return end
  cam.CameraSubject = hum
  spectating = true
 end})
 players:Button({Text = "Stop spectating", ButtonText = "Stop", Callback = function() stopSpectating() end})
 local server = utilTab:Section({Title = "Server and session", Column = 1})
 F.antiafk.control = server:Toggle({Text = "Anti-AFK", Default = false, Flag = "UT_AntiAfk",
  Callback = function(v) setFeature(F.antiafk, v) end})
 F.lowgfx.control = server:Toggle({Text = "Low graphics", Default = false, Flag = "UT_LowGraphics",
  Callback = function(v) setFeature(F.lowgfx, v) end})
 server:Button({Text = "Reset character", ButtonText = "Reset", Callback = function()
  local hum = getHumanoid()
  if hum then hum.Health = 0 else notify("warning", "Reset", "No character to reset") end
 end})
 server:Button({Text = "Rejoin this server", ButtonText = "Rejoin", Callback = function()
  local ok, err = pcall(function() TeleportService:TeleportToPlaceInstance(game.PlaceId, game.JobId, LocalPlayer) end)
  if not ok then notify("error", "Rejoin", tostring(err)) end
 end})
 server:Button({Text = "Hop to another public server", ButtonText = "Hop", Callback = function()
  task.spawn(hopServer)
 end})
 server:Button({Text = "Copy rejoin script", ButtonText = "Copy", Callback = function()
  copyText("Rejoin script", string.format("game:GetService(\"TeleportService\"):TeleportToPlaceInstance(%d, \"%s\", game.Players.LocalPlayer)", game.PlaceId, tostring(game.JobId)))
 end})

 local infoTab = win:Tab({Name = "Inspect", Icon = "monitor", Description = "Read-only game and player inspection"})
 local info = infoTab:Section({Title = "Game and player (read-only)", Column = 1})
 info:Button({Text = "Game & Server Info", ButtonText = "Inspect", Callback = function()
  notify("info", "Game Info", "Place " .. tostring(game.PlaceId) .. " | players " .. tostring(#Players:GetPlayers()) .. " | server " .. tostring(game.JobId):sub(1, 12))
 end})
 info:Button({Text = "Player Stats", ButtonText = "Inspect", Callback = function()
  local stats = LocalPlayer:FindFirstChild("leaderstats")
  if not stats then notify("info", "Player Stats", "No leaderstats exposed by this game") return end
  local items = {}
  for _, value in ipairs(stats:GetChildren()) do
   if #items >= 12 then break end
   if value:IsA("ValueBase") then items[#items + 1] = value.Name .. ": " .. tostring(value.Value) end
  end
  notify("info", "Player Stats", #items > 0 and table.concat(items, " | ") or "No readable values")
 end})
 info:Button({Text = "Character Status", ButtonText = "Inspect", Callback = function()
  local hum, root = getHumanoid(), getRoot()
  if not LocalPlayer.Character then notify("info", "Character", "Character unavailable") return end
  local bits = {}
  if hum then
   bits[#bits + 1] = "Health " .. math.floor(hum.Health)
   bits[#bits + 1] = "WalkSpeed " .. math.floor(hum.WalkSpeed)
  end
  if root then bits[#bits + 1] = string.format("Position %.1f, %.1f, %.1f", root.Position.X, root.Position.Y, root.Position.Z) end
  notify("info", "Character", table.concat(bits, " | "))
 end})
 info:Button({Text = "Nearby Prompts", ButtonText = "Inspect", Callback = function()
  local root = getRoot()
  if not root then notify("info", "Prompts", "No character position") return end
  local nearby, queue, cursor, seen = {}, {Workspace}, 1, 0
  while cursor <= #queue and seen < 1200 and #nearby < 8 do
   local obj = queue[cursor]
   cursor = cursor + 1
   seen = seen + 1
   if obj:IsA("ProximityPrompt") then
    local parent = obj.Parent
    if parent and parent:IsA("BasePart") and (parent.Position - root.Position).Magnitude <= 40 then
     nearby[#nearby + 1] = tostring(obj.ActionText ~= "" and obj.ActionText or obj.Name):sub(1, 30)
    end
   end
   local okChildren, children = pcall(function() return obj:GetChildren() end)
   if okChildren then
    for _, child in ipairs(children) do
     if #queue >= 1200 then break end
     queue[#queue + 1] = child
    end
   end
  end
  notify("info", "Nearby Prompts", #nearby > 0 and table.concat(nearby, " | ") or "None in sampled area")
 end})
 local caps = infoTab:Section({Title = "Executor capabilities", Column = 1})
 local executorName = "unknown"
 if type(identifyexecutor) == "function" then
  local okName, name = pcall(identifyexecutor)
  if okName and name then executorName = tostring(name) end
 end
 caps:Label("Executor: " .. executorName)
 caps:Label("Drawing library (aim FOV circle): " .. ((type(Drawing) == "table" and type(Drawing.new) == "function") and "yes" or "no"))
 caps:Label("Hidden UI container (ESP): " .. (type(gethui) == "function" and "yes" or "no, using CoreGui"))
 caps:Label("Clipboard: " .. (type(setclipboard) == "function" and "yes" or "no"))
 caps:Label("Built for place " .. tostring(BUILT_FOR_PLACE) .. "; none of these features is verified in-game yet")

 local settingsTab = win:Tab({Name = "UI Settings", Icon = "settings", Description = "Keybind, stop all, unload"})
 local controls = settingsTab:Section({Title = "Settings", Column = 1})
 controls:Keybind({Text = "Toggle UI Keybind", Default = Enum.KeyCode.RightControl, Mode = "Toggle", Flag = "UT_UIKeybind",
  OnChanged = function(key) win:SetKeybind(key) end})
 controls:Button({Text = "Switch every feature off", ButtonText = "Stop all", Callback = function()
  stopSpectating()
  for _, feature in ipairs(features) do setFeature(feature, false) end
 end})
 controls:Button({Text = "Unload Script", ButtonText = "Unload", Callback = function() unload() end})
end)
if not built then
 unload()
 warn("[ScriptBot] toolkit startup failed: " .. tostring(buildError))
 return
end
print("SnowyStudios loaded for " .. tostring(BUILT_FOR_PLACE))
'''

_LEARNED_ENGINE = r'''-- ============================== Learned (data from the learning phase) ==============================
-- LEARNED is produced by the bot after it dumped this game's client: exact paths of the interaction
-- points it found, what firing them visibly did, enemy names, locations, and remote calls the game
-- made itself. Nothing here is guessed: a feature exists only if the dump contained its targets.
local pathCache = setmetatable({}, {__mode = "v"})
local function resolvePath(path)
 local cached = pathCache[path]
 if cached and cached.Parent then return cached end
 local node
 local first = true
 for segment in path:gmatch("[^.]+") do
  if first then
   local ok, service = pcall(function() return game:GetService(segment) end)
   node = ok and service or game:FindFirstChild(segment)
   first = false
  else
   node = node and node:FindFirstChild(segment)
  end
  if not node then return nil end
 end
 pathCache[path] = node
 return node
end
-- every object that shares a learned path (dozens of identical pickups); resolvePath only returns the first
local function resolveAll(path)
 local nodes
 local first = true
 for segment in path:gmatch("[^.]+") do
  local nextNodes = {}
  if first then
   local ok, service = pcall(function() return game:GetService(segment) end)
   local node = ok and service or game:FindFirstChild(segment)
   if node then nextNodes[1] = node end
   first = false
  else
   for _, node in ipairs(nodes) do
    for _, child in ipairs(node:GetChildren()) do
     if child.Name == segment then nextNodes[#nextNodes + 1] = child end
    end
   end
  end
  if #nextNodes == 0 then return {} end
  while #nextNodes > 400 do nextNodes[#nextNodes] = nil end
  nodes = nextNodes
 end
 return nodes
end
local function pressButton(button)
 if type(getconnections) ~= "function" then error("this executor has no getconnections") end
 local pressed = false
 for _, signalName in ipairs({"Activated", "MouseButton1Click"}) do
  local okSig, list = pcall(function() return getconnections(button[signalName]) end)
  if okSig and type(list) == "table" then
   for _, connection in ipairs(list) do
    if pcall(function() connection:Fire() end) then pressed = true end
   end
  end
 end
 return pressed
end
local lastPosition
local learnedFeatures = {}
local lastSeen = {}
if LEARNED then
 opts.learnedSeek, opts.replayInterval, opts.attackRange = false, 1.5, 12
 for _, group in ipairs(LEARNED.groups) do
  local list = {}
  local multi = {}
  for _, path in ipairs(group.multi or {}) do multi[path] = true end
  for _, path in ipairs(group.prompts or {}) do list[#list + 1] = {kind = "prompt", path = path, multi = multi[path]} end
  for _, path in ipairs(group.clicks or {}) do list[#list + 1] = {kind = "click", path = path, multi = multi[path]} end
  for _, path in ipairs(group.touches or {}) do list[#list + 1] = {kind = "touch", path = path, multi = multi[path]} end
  for _, path in ipairs(group.buttons or {}) do list[#list + 1] = {kind = "button", path = path} end
  local feature = newFeature("Auto " .. group.label:lower(), function(f)
   local resolvable = 0
   for _, target in ipairs(f.list) do
    if (target.multi and #resolveAll(target.path) > 0) or (not target.multi and resolvePath(target.path)) then
     resolvable = resolvable + 1
    end
   end
   if resolvable == 0 then
    error("none of the " .. tostring(#f.list) .. " learned targets exist in this server; the game changed or this is another place, learn it again")
   end
   for _, target in ipairs(f.list) do
    if target.kind == "prompt" and type(fireproximityprompt) ~= "function" then error("this executor has no fireproximityprompt") end
    if target.kind == "click" and type(fireclickdetector) ~= "function" then error("this executor has no fireclickdetector") end
    if target.kind == "touch" and type(firetouchinterest) ~= "function" then error("this executor has no firetouchinterest") end
   end
   f.cursor = 0
   local elapsed = 0
   local interval = group.spends and math.max(1, opts.autoInterval) or opts.autoInterval
   local clock = 0
   listen(f, RunService.Heartbeat, function(dt)
    clock = clock + dt
    elapsed = elapsed + dt
    if elapsed < interval then return end
    elapsed = 0
    local root = getRoot()
    if not root then return end
    local acted, positional = false, {}
    for _, target in ipairs(f.list) do
     local insts
     if target.multi then
      -- the copies change as the game spawns and removes them, so the list is refreshed every few seconds
      if not target.insts or clock - (target.at or -10) > 3 then
       target.insts, target.at = resolveAll(target.path), clock
      end
      insts = target.insts
     else
      local one = resolvePath(target.path)
      insts = one and {one} or {}
     end
     for _, inst in ipairs(insts) do
      if inst.Parent then
       if target.kind == "button" then
        if inst.Visible and pressButton(inst) then acted = true end
       else
        local part = (target.kind == "touch") and inst or interactionPart(inst)
        if part then
         positional[#positional + 1] = part
         if (part.Position - root.Position).Magnitude <= opts.autoRange then
          if target.kind == "prompt" then
           if inst.Enabled then fireproximityprompt(inst) acted = true end
          elseif target.kind == "click" then
           fireclickdetector(inst) acted = true
          else
           firetouchinterest(root, part, 0)
           task.delay(0.05, function() pcall(firetouchinterest, root, part, 1) end)
           acted = true
          end
         end
        end
       end
      end
     end
    end
    if not acted and opts.learnedSeek and #positional > 0 then
     if not travel.goal then
      f.cursor = f.cursor % #positional + 1
      lastPosition = root.Position
      travelTo(positional[f.cursor].Position)
     end
    end
   end)
  end)
  feature.list = list
  feature.usesTravel = true
  learnedFeatures[#learnedFeatures + 1] = {feature = feature, group = group}
 end

 for _, replay in ipairs(LEARNED.replays or {}) do
  local feature = newFeature("Replay " .. replay.label, function(f)
   local first = resolvePath(replay.remote)
   if not first then error("the remote no longer exists in this server: " .. replay.remote .. "; learn the game again") end
   local elapsed = 0
   listen(f, RunService.Heartbeat, function(dt)
    elapsed = elapsed + dt
    if elapsed < math.max(1, opts.replayInterval) then return end
    elapsed = 0
    local remote = resolvePath(replay.remote)
    if not remote then error("remote no longer exists: " .. replay.remote) end
    if replay.method == "FireServer" and remote:IsA("RemoteEvent") then
     remote:FireServer(table.unpack(replay.args))
    elseif replay.method == "InvokeServer" and remote:IsA("RemoteFunction") then
     task.spawn(function() pcall(function() remote:InvokeServer(table.unpack(replay.args)) end) end)
    else
     error("remote class changed: " .. replay.remote)
    end
   end)
  end)
  learnedFeatures[#learnedFeatures + 1] = {feature = feature, replay = replay}
 end

 if #(LEARNED.enemies or {}) > 0 then
  local enemyNames = {}
  for _, name in ipairs(LEARNED.enemies) do enemyNames[name:lower()] = true end
  local function isEnemy(model)
   if not (model and model:IsA("Model")) or Players:GetPlayerFromCharacter(model) then return false end
   return enemyNames[(model.Name:gsub("[%d_%-%s]+$", "")):lower()] == true
  end
  local function nearestEnemy(f, maxDistance)
   local root = getRoot()
   if not root then return nil end
   local best, bestDist
   local kept = {}
   for _, hum in ipairs(f.items) do
    if hum.Parent then
     kept[#kept + 1] = hum
     local model = hum.Parent
     if hum.Health > 0 and isEnemy(model) then
      local part = model:FindFirstChild("HumanoidRootPart") or model.PrimaryPart
      if part then
       local dist = (part.Position - root.Position).Magnitude
       if dist <= maxDistance and (bestDist == nil or dist < bestDist) then best, bestDist = part, dist end
      end
     end
    end
   end
   f.items = kept
   return best, bestDist
  end
  F.enemyEsp = newFeature("Enemy ESP", function(f)
   if not espParent() then error("no place to parent ESP objects") end
   trackClass(f, "Humanoid")
   f.marks = {}
   local elapsed = 1
   listen(f, RunService.Heartbeat, function(dt)
    elapsed = elapsed + dt
    if elapsed < 0.4 then return end
    elapsed = 0
    local shown = 0
    for _, hum in ipairs(f.items) do
     local model = hum.Parent
     if model and hum.Health > 0 and isEnemy(model) and shown < 30 then
      shown = shown + 1
      if not f.marks[model] then
       local hl = Instance.new("Highlight")
       hl.FillTransparency = 0.7
       hl.FillColor, hl.OutlineColor = ENEMY_COLOR, ENEMY_COLOR
       hl.DepthMode = Enum.HighlightDepthMode.AlwaysOnTop
       hl.Adornee = model
       hl.Parent = espParent()
       f.marks[model] = hl
      end
     elseif f.marks[model] then
      pcall(function() f.marks[model]:Destroy() end)
      f.marks[model] = nil
     end
    end
    for model, hl in pairs(f.marks) do
     if not model.Parent then pcall(function() hl:Destroy() end) f.marks[model] = nil end
    end
   end)
  end, function(f)
   for _, hl in pairs(f.marks or {}) do pcall(function() hl:Destroy() end) end
   f.marks, f.items = nil, nil
   if espFolder and #espFolder:GetChildren() == 0 then
    pcall(function() espFolder:Destroy() end)
    espFolder = nil
   end
  end)
  F.enemyAttack = newFeature("Auto attack enemies", function(f)
   trackClass(f, "Humanoid")
   local elapsed = 0
   listen(f, RunService.Heartbeat, function(dt)
    elapsed = elapsed + dt
    if elapsed < 0.25 then return end
    elapsed = 0
    local char, hum = LocalPlayer.Character, getHumanoid()
    if not (char and hum) then return end
    local tool = char:FindFirstChildOfClass("Tool")
    if not tool then
     local backpack = LocalPlayer:FindFirstChild("Backpack")
     tool = backpack and backpack:FindFirstChildOfClass("Tool")
     if tool then hum:EquipTool(tool) end
    end
    if not tool then return end
    local target, dist = nearestEnemy(f, opts.autoRange * 6)
    if not target then return end
    if dist > opts.attackRange then
     if not opts.learnedSeek then return end
     if not travel.goal then travelTo(target.Position + Vector3.new(0, 0, 5)) end
     return -- swing only once the glide has brought the body into range
    end
    tool:Activate()
   end)
  end, function(f) f.items = nil end)
  F.enemyAttack.usesTravel = true
 end
end

'''

_LEARNED_UI = r''' if LEARNED then
  local learnTab = win:Tab({Name = "Learned", Icon = "brain", Description = "Features chosen from this game's own dump"})
  local learnInfo = learnTab:Section({Title = "What was learned (inferred from names and observed effects, not proven)", Column = 1})
  local stats = LEARNED.stats
  learnInfo:Label(string.format("Dumped %d objects: %d remotes, %d prompts, %d buttons", stats.objects, stats.remotes, stats.prompts, stats.buttons))
  learnInfo:Label(string.format("Probe fired %d targets; %d produced a visible effect", stats.probed, stats.effects))
  if #LEARNED.currencies > 0 then learnInfo:Label("Currencies: " .. table.concat(LEARNED.currencies, ", ")) end
  learnInfo:Button({Text = "Show currencies now", ButtonText = "Show", Callback = function()
   local board = LocalPlayer:FindFirstChild("leaderstats")
   local items = {}
   if board then
    for _, value in ipairs(board:GetChildren()) do
     if value:IsA("ValueBase") and #items < 10 then items[#items + 1] = value.Name .. ": " .. tostring(value.Value) end
    end
   end
   notify("info", "Currencies", #items > 0 and table.concat(items, " | ") or "No leaderstats in this game")
  end})
  local learnAuto = learnTab:Section({Title = "Automation chosen from the dump (exact paths)", Column = 1})
  for index, entry in ipairs(learnedFeatures) do
   local label
   if entry.group then
    local group = entry.group
    local proof = group.verified and ("seen working: " .. group.effect) or "NOT seen working, inferred from names"
    label = string.format("Auto %s (%d targets, %s)%s", group.label:lower(), #entry.feature.list, proof,
     group.spends and " - spends in-game currency" or "")
    if group.why and group.why ~= "" then learnAuto:Label("  " .. group.why) end
   else
    label = "Replay: " .. entry.replay.label .. " (" .. entry.replay.method .. ", seen " .. entry.replay.evidence .. ")"
   end
   entry.feature.control = learnAuto:Toggle({Text = label, Default = false, Flag = "UT_Learned" .. tostring(index),
    Callback = function(v) setFeature(entry.feature, v) end})
  end
  learnAuto:Toggle({Text = "Walk to learned targets when none in range", Default = false, Flag = "UT_LearnedSeek",
   Callback = function(v) opts.learnedSeek = v end})
  learnAuto:Slider({Text = "Replay interval", Min = 1, Max = 10, Default = opts.replayInterval, Decimals = 1, Suffix = " s", Flag = "UT_ReplayInterval",
   Callback = function(v) opts.replayInterval = v end})
  if #LEARNED.locations > 0 then
   local learnMove = learnTab:Section({Title = "Learned locations", Column = 1})
   local names, byName = {}, {}
   for index, location in ipairs(LEARNED.locations) do
    local name = location.name
    if byName[name] then name = name .. " #" .. tostring(index) end
    byName[name] = location
    names[#names + 1] = name
   end
   local picked = names[1]
   local locationDropdown = learnMove:Dropdown({Text = "Location", Options = names, Default = names[1], Flag = "UT_Location",
    Callback = function(v) picked = v end})
   learnMove:Button({Text = "Go to location", ButtonText = "Go", Callback = function()
    local okGet, current = pcall(function() return locationDropdown:Get() end)
    local location = byName[(okGet and type(current) == "string") and current or picked]
    local root = getRoot()
    if not (location and root) then notify("warning", "Go to location", "Pick a location and wait for your character") return end
    lastPosition = root.Position
    travelTo(Vector3.new(location.x, location.y, location.z))
   end})
   learnMove:Button({Text = "Back to previous position", ButtonText = "Back", Callback = function()
    if lastPosition then travelTo(lastPosition) else notify("info", "Back", "No previous position saved") end
   end})
  end
  if F.enemyEsp then
   local learnCombat = learnTab:Section({Title = "Enemies seen: " .. table.concat(LEARNED.enemies, ", "), Column = 1})
   F.enemyEsp.control = learnCombat:Toggle({Text = "Enemy ESP", Default = false, Flag = "UT_EnemyEsp",
    Callback = function(v) setFeature(F.enemyEsp, v) end})
   F.enemyAttack.control = learnCombat:Toggle({Text = "Auto attack enemies (uses your tool; uncalibrated)", Default = false, Flag = "UT_EnemyAttack",
    Callback = function(v) setFeature(F.enemyAttack, v) end})
  end
 end
 '''
