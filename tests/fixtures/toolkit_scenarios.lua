-- Scenario driver for the universal toolkit. Returns {checks = n, failures = {...}}.
-- It runs against roblox_sim.lua, so a pass means the logic holds in that model, not that Roblox agrees.
return function(Sim, source)
 local checks, failures = 0, {}
 local function check(name, cond, detail)
  checks = checks + 1
  if not cond then failures[#failures + 1] = name .. (detail and (" :: " .. tostring(detail)) or "") end
 end
 local function near(a, b, eps) return math.abs(a - b) <= (eps or 1e-6) end
 local function scenario(name, config, body)
  local world = Sim.new(source, config)
  local ok, err = world.run()
  if not ok then failures[#failures + 1] = name .. " :: startup error: " .. tostring(err) return end
  local okBody, bodyErr = xpcall(function() body(world) end, function(e) return debug.traceback(tostring(e), 2) end)
  if not okBody then failures[#failures + 1] = name .. " :: scenario crashed: " .. tostring(bodyErr) end
 end

 -- 1. startup: UI built, nothing mutated, unload hook bound before any feature runs
 scenario("startup", {}, function(w)
  local V3 = w.V3
  local tabNames = {}
  for _, t in ipairs(w.window.tabs) do tabNames[#tabNames + 1] = t.name end
  check("startup tabs", table.concat(tabNames, ",") == "Movement,Visuals,Combat,Automation,Utility,Inspect,UI Settings", table.concat(tabNames, ","))
  check("startup unload hook", type(w.genv.SnowyStudiosUnload) == "function")
  check("startup printed ready line", w.prints and w.prints[#w.prints] == "SnowyStudios loaded for 123", w.prints and w.prints[#w.prints])
  local hum = w.me.Character:FindFirstChildOfClass("Humanoid")
  check("startup leaves WalkSpeed", hum.WalkSpeed == 16)
  check("startup leaves gravity", w.workspace.Gravity == 196.2)
  check("startup leaves lighting", w.lighting.Brightness == 1)
  check("startup binds no render steps", next(w.bound) == nil)
  check("startup has no live connections to game events", w.liveConnections() == 0, w.liveConnections())
  check("startup no warnings", w.warnings == nil, w.warnings and w.warnings[1])
  for _, c in ipairs(w.controls) do
   if c.kind == "Toggle" and c.props.Text:find("^ESP") == nil and c.props.Text:find("^Aim ignores") == nil and c.props.Text:find("^Aim needs") == nil then
    check("toggle default off: " .. c.props.Text, c.props.Default == false)
   end
  end
 end)

 -- 2. walk speed: applies, resists external resets, follows the slider, restores, survives respawn
 scenario("walk speed", {}, function(w)
  local hum = w.me.Character:FindFirstChildOfClass("Humanoid")
  w.control("Walk speed"):Set(true)
  check("speed applied", hum.WalkSpeed == 50, hum.WalkSpeed)
  hum.WalkSpeed = 16
  check("speed re-applied after game reset", hum.WalkSpeed == 50, hum.WalkSpeed)
  w.control("Walk speed value"):Set(120)
  check("speed follows slider", hum.WalkSpeed == 120, hum.WalkSpeed)
  local newChar = w.respawn(w.me)
  local newHum = newChar:FindFirstChildOfClass("Humanoid")
  check("speed applied to respawned character", newHum.WalkSpeed == 120, newHum.WalkSpeed)
  w.control("Walk speed"):Set(false)
  check("speed restored on toggle off", newHum.WalkSpeed == 16, newHum.WalkSpeed)
  check("speed off leaves no connections", w.liveConnections() == 0, w.liveConnections())
 end)

 -- 3. jump power for both humanoid jump models
 scenario("jump", {}, function(w)
  local hum = w.me.Character:FindFirstChildOfClass("Humanoid")
  w.control("Jump power"):Set(true)
  check("jump power applied", hum.JumpPower == 100, hum.JumpPower)
  w.control("Jump power"):Set(false)
  check("jump power restored", hum.JumpPower == 50, hum.JumpPower)
  hum.UseJumpPower = false
  w.control("Jump power"):Set(true)
  check("jump height applied", near(hum.JumpHeight, 14.4, 1e-6), hum.JumpHeight)
  w.control("Jump power"):Set(false)
  check("jump height restored", near(hum.JumpHeight, 7.2, 1e-6) and hum.UseJumpPower == false, hum.JumpHeight)
 end)

 -- 4. fly
 scenario("fly", {}, function(w)
  local V3 = w.V3
  local char = w.me.Character
  local hum, root = char:FindFirstChildOfClass("Humanoid"), char:FindFirstChild("HumanoidRootPart")
  w.control("Fly (move stick/WASD, Space/E up, Shift/Q down; camera pitch steers)"):Set(true)
  local lv = root:FindFirstChild("UT_FlyVelocity")
  check("fly creates velocity constraint", lv ~= nil)
  check("fly stands the humanoid down", hum.PlatformStand == true)
  w.heartbeat(0.016)
  check("fly hovers with no input", lv.VectorVelocity.Magnitude < 1e-9, lv.VectorVelocity.Magnitude)
  hum.MoveDirection = V3.new(0, 0, -1) -- forward relative to a camera that looks down -Z
  w.heartbeat(0.016)
  check("fly moves along the camera at flySpeed", near(lv.VectorVelocity.Magnitude, 60, 1e-6), lv.VectorVelocity.Magnitude)
  check("fly forward is -Z", lv.VectorVelocity.Z < -59, lv.VectorVelocity.Z)
  hum.MoveDirection = V3.new(0, 0, 0)
  w.keys[w.Enum.KeyCode.Space] = true
  w.heartbeat(0.016)
  check("fly ascends on Space", lv.VectorVelocity.Y > 59, lv.VectorVelocity.Y)
  w.keys[w.Enum.KeyCode.Space] = nil
  w.control("Fly speed"):Set(100)
  hum.MoveDirection = V3.new(0, 0, -1)
  w.heartbeat(0.016)
  check("fly speed slider", near(lv.VectorVelocity.Magnitude, 100, 1e-6), lv.VectorVelocity.Magnitude)
  local newChar = w.respawn(w.me)
  check("fly re-attaches after respawn", newChar:FindFirstChild("HumanoidRootPart"):FindFirstChild("UT_FlyVelocity") ~= nil)
  w.control("Fly (move stick/WASD, Space/E up, Shift/Q down; camera pitch steers)"):Set(false)
  local newRoot = newChar:FindFirstChild("HumanoidRootPart")
  check("fly cleanup removes movers", newRoot:FindFirstChild("UT_FlyVelocity") == nil and newRoot:FindFirstChild("UT_FlyOrientation") == nil and newRoot:FindFirstChild("UT_FlyAttachment") == nil)
  check("fly cleanup restores platform stand", newChar:FindFirstChildOfClass("Humanoid").PlatformStand == false)
  check("fly leaves no connections", w.liveConnections() == 0, w.liveConnections())
 end)

 -- 5. noclip
 scenario("noclip", {}, function(w)
  local char = w.me.Character
  local root = char:FindFirstChild("HumanoidRootPart")
  local head = char:FindFirstChild("Head")
  head.CanCollide = false -- already non-colliding: must stay that way after restore
  w.control("Noclip"):Set(true)
  w.stepped(0.016)
  check("noclip disables collisions", root.CanCollide == false)
  w.control("Noclip"):Set(false)
  check("noclip restores collisions", root.CanCollide == true)
  check("noclip keeps parts that were already non-colliding", head.CanCollide == false)
  check("noclip leaves no connections", w.liveConnections() == 0)
 end)

 -- 6. infinite jump + gravity
 scenario("infinite jump and gravity", {}, function(w)
  w.control("Infinite jump"):Set(true)
  local runUis
  for _, c in ipairs(w.connections) do if c.signal.name == "JumpRequest" and c.Connected then runUis = c.signal end end
  check("infinite jump connected to JumpRequest", runUis ~= nil)
  runUis:Fire()
  local changed = false
  for _, call in ipairs(w.calls) do if call[1] == "ChangeState" and call[2] == "Jumping" then changed = true end end
  check("infinite jump changes state to Jumping", changed)
  w.control("Infinite jump"):Set(false)
  w.control("Custom gravity"):Set(true)
  check("gravity applied", w.workspace.Gravity == 100, w.workspace.Gravity)
  w.workspace.Gravity = 196.2
  check("gravity re-applied after game reset", w.workspace.Gravity == 100, w.workspace.Gravity)
  w.control("Gravity value"):Set(40)
  check("gravity follows slider", w.workspace.Gravity == 40)
  w.control("Custom gravity"):Set(false)
  check("gravity restored", w.workspace.Gravity == 196.2, w.workspace.Gravity)
 end)

 -- 7. click teleport (mouse and touch paths)
 scenario("click teleport", {}, function(w)
  local V3 = w.V3
  w.control("Click teleport (Ctrl+Click or tap in world)"):Set(true)
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  local began, tap
  for _, c in ipairs(w.connections) do
   if c.Connected and c.signal.name == "InputBegan" then began = c.signal end
   if c.Connected and c.signal.name == "TouchTapInWorld" then tap = c.signal end
  end
  check("click teleport listens for touch taps", tap ~= nil)
  began:Fire({UserInputType = w.Enum.UserInputType.MouseButton1}, false)
  check("plain click does not teleport", root.CFrame.Position.X == 0)
  w.keys[w.Enum.KeyCode.LeftControl] = true
  began:Fire({UserInputType = w.Enum.UserInputType.MouseButton1}, true)
  check("click on UI does not teleport", root.CFrame.Position.X == 0)
  began:Fire({UserInputType = w.Enum.UserInputType.MouseButton1}, false)
  local p = root.CFrame.Position
  check("ctrl+click teleports above the hit", p.X == 40 and p.Y == 11 and p.Z == -25, p.X .. "," .. p.Y .. "," .. p.Z)
  w.rayHit = function() return {Position = V3.new(5, 1, 6)} end
  tap:Fire({X = 100, Y = 100}, false)
  p = root.CFrame.Position
  check("touch tap teleports to ray hit", p.X == 5 and p.Y == 4 and p.Z == 6, p.X .. "," .. p.Y .. "," .. p.Z)
  w.control("Click teleport (Ctrl+Click or tap in world)"):Set(false)
  check("click teleport leaves no connections", w.liveConnections() == 0)
 end)

 -- 8. ESP
 scenario("esp", {gethui = true}, function(w)
  local V3 = w.V3
  local team = {}
  local near1 = w.addPlayer("Near", {display = "NearDisplay", position = V3.new(30, 5, 0)})
  local far1 = w.addPlayer("Far", {position = V3.new(4000, 5, 0)})
  w.addPlayer("Dead", {position = V3.new(10, 5, 0)})
  w.playerList[#w.playerList].Character:FindFirstChildOfClass("Humanoid").Health = 0
  w.control("Player ESP"):Set(true)
  w.heartbeat(0.3)
  local container = w.hui:FindFirstChildOfClass("Folder")
  check("esp parents objects under gethui", container ~= nil)
  local highlights = 0
  for _, d in ipairs(container:GetChildren()) do if d.ClassName == "Highlight" then highlights = highlights + 1 end end
  check("esp highlights only the near living player", highlights == 1, highlights)
  local label
  for _, d in ipairs(container:GetDescendants()) do if d.ClassName == "TextLabel" then label = d end end
  check("esp label has name, health, distance", label and label.Text == "NearDisplay\n100 HP | 30m", label and label.Text)
  w.control("ESP max distance"):Set(5000)
  w.heartbeat(0.3)
  highlights = 0
  for _, d in ipairs(container:GetChildren()) do if d.ClassName == "Highlight" then highlights = highlights + 1 end end
  check("esp max distance slider reveals far player", highlights == 2, highlights)
  w.control("ESP show names"):Set(false)
  w.heartbeat(0.3)
  for _, d in ipairs(container:GetDescendants()) do if d.ClassName == "TextLabel" and d.Text:find("NearDisplay") then label = d end end
  check("esp names toggle", label.Text:find("NearDisplay") == nil, label.Text)
  w.removePlayer(far1)
  local count = 0
  for _, d in ipairs(container:GetChildren()) do if d.ClassName == "Highlight" then count = count + 1 end end
  check("esp drops a player who leaves", count == 1, count)
  local respawned = w.respawn(near1)
  w.heartbeat(0.3)
  local adornee
  for _, d in ipairs(container:GetChildren()) do if d.ClassName == "Highlight" then adornee = d.Adornee end end
  check("esp follows a respawned character", adornee == respawned)
  w.control("Player ESP"):Set(false)
  check("esp cleanup removes folder", w.hui:FindFirstChildOfClass("Folder") == nil)
  check("esp leaves no connections", w.liveConnections() == 0)
 end)

 -- 9. ESP team handling
 scenario("esp teams", {gethui = true}, function(w)
  local V3 = w.V3
  local red = {Name = "Red"}
  w.me.Team = red
  w.addPlayer("Mate", {team = red, color = "red", position = V3.new(15, 5, 0)})
  w.addPlayer("Rival", {team = {Name = "Blue"}, color = "blue", position = V3.new(25, 5, 0)})
  w.control("Player ESP"):Set(true)
  w.control("ESP hide teammates"):Set(true)
  w.heartbeat(0.3)
  local container = w.hui:FindFirstChildOfClass("Folder")
  local n = 0
  for _, d in ipairs(container:GetChildren()) do if d.ClassName == "Highlight" then n = n + 1 end end
  check("esp hides teammates when asked", n == 1, n)
  w.control("ESP hide teammates"):Set(false)
  w.heartbeat(0.3)
  n = 0
  for _, d in ipairs(container:GetChildren()) do if d.ClassName == "Highlight" then n = n + 1 end end
  check("esp shows teammates again", n == 2, n)
 end)

 -- 10. aim assist
 scenario("aim assist", {}, function(w)
  local V3 = w.V3
  local target = w.addPlayer("Target", {position = V3.new(0, 10, -50)})
  local headPart = target.Character:FindFirstChild("Head")
  w.data(headPart).props.CFrame = w.CF.new(V3.new(10, 10, -50))
  w.control("Aim assist"):Set(true)
  check("aim binds one render step", (function() local n = 0 for _ in pairs(w.bound) do n = n + 1 end return n end)() == 1)
  check("aim draws an FOV circle when Drawing exists", w.circle ~= nil)
  local before = w.camera.CFrame.LookVector.X
  w.renderStep(0.016)
  check("aim does nothing while the activation button is up", w.camera.CFrame.LookVector.X == before)
  w.mouseButtons[w.Enum.UserInputType.MouseButton2] = true
  w.renderStep(0.016)
  local after = w.camera.CFrame.LookVector
  check("aim turns the camera toward the target", after.X > before, after.X)
  check("aim smoothing is partial, not a snap", after.X < 0.19, after.X)
  w.control("Aim smoothing (1 = instant)"):Set(1)
  w.renderStep(0.016)
  local snapped = w.camera.CFrame.LookVector
  local want = (headPart.CFrame.Position - w.camera.CFrame.Position).Unit
  check("aim smoothing 1 snaps onto the target", near(snapped.X, want.X, 1e-6), snapped.X .. " vs " .. want.X)
  -- FOV limit: the target sits 100 px from the cursor, so a 40 px radius must exclude it
  w.control("Aim FOV radius"):Set(40)
  w.data(w.camera).props.CFrame = w.CF.new(V3.new(0, 10, 0), V3.new(0, 10, -10))
  local keep = w.camera.CFrame.LookVector.X
  w.renderStep(0.016)
  check("aim ignores targets outside the FOV circle", w.camera.CFrame.LookVector.X == keep)
  -- wall check
  w.control("Aim FOV radius"):Set(600)
  local wall = w.newPart("Wall", V3.new(10, 10, -25))
  w.rayHit = function() return {Instance = wall} end
  local keep2 = w.camera.CFrame.LookVector.X
  w.data(w.camera).props.CFrame = w.CF.new(V3.new(0, 10, 0), V3.new(0, 10, -10))
  keep2 = w.camera.CFrame.LookVector.X
  w.renderStep(0.016)
  check("aim respects line of sight", w.camera.CFrame.LookVector.X == keep2, w.camera.CFrame.LookVector.X)
  w.control("Aim needs line of sight"):Set(false)
  w.renderStep(0.016)
  check("aim can ignore walls when asked", w.camera.CFrame.LookVector.X ~= keep2)
  -- team check
  w.control("Aim needs line of sight"):Set(true)
  w.rayHit = nil
  local red = {Name = "Red"}
  w.me.Team = red
  target.Team = red
  w.data(w.camera).props.CFrame = w.CF.new(V3.new(0, 10, 0), V3.new(0, 10, -10))
  keep2 = w.camera.CFrame.LookVector.X
  w.renderStep(0.016)
  check("aim ignores teammates", w.camera.CFrame.LookVector.X == keep2)
  w.control("Aim assist"):Set(false)
  check("aim unbinds its render step", next(w.bound) == nil)
  check("aim removes its circle", w.circle.removed == true)
 end)

 -- 11. aim without Drawing, touch-only default mode
 scenario("aim touch-only and no Drawing", {drawing = false, touchOnly = true}, function(w)
  local V3 = w.V3
  local dropdown = w.control("Aim activation")
  check("touch-only devices default to always-on aiming", dropdown.props.Default == "Always on", dropdown.props.Default)
  local target = w.addPlayer("T", {position = V3.new(0, 10, -50)})
  w.data(target.Character:FindFirstChild("Head")).props.CFrame = w.CF.new(V3.new(10, 10, -50))
  w.control("Aim assist"):Set(true)
  w.renderStep(0.016)
  check("aim works without the Drawing library", w.camera.CFrame.LookVector.X > 0)
  check("no circle was created", w.circle == nil)
 end)

 -- 12. fullbright, fov, zoom, low graphics
 scenario("visual toggles", {}, function(w)
  w.control("Fullbright"):Set(true)
  w.heartbeat(0.6)
  check("fullbright applied", w.lighting.Brightness == 2 and w.lighting.ClockTime == 14 and w.lighting.GlobalShadows == false)
  w.lighting.Brightness = 0
  w.heartbeat(0.6)
  check("fullbright re-applied after game change", w.lighting.Brightness == 2)
  w.control("Fullbright"):Set(false)
  check("fullbright restored", w.lighting.Brightness == 1 and w.lighting.ClockTime == 6 and w.lighting.GlobalShadows == true and w.lighting.FogEnd == 500)
  w.control("Custom field of view"):Set(true)
  w.renderStep(0.016)
  check("fov applied", w.camera.FieldOfView == 90, w.camera.FieldOfView)
  w.control("Field of view value"):Set(110)
  w.camera.FieldOfView = 70
  w.renderStep(0.016)
  check("fov follows slider and beats a reset", w.camera.FieldOfView == 110)
  w.control("Custom field of view"):Set(false)
  check("fov restored", w.camera.FieldOfView == 70 and next(w.bound) == nil)
  w.control("Camera zoom unlock"):Set(true)
  check("zoom unlocked", w.me.CameraMaxZoomDistance == 10000 and w.me.CameraMinZoomDistance == 0 and w.me.CameraMode == w.Enum.CameraMode.Classic)
  w.control("Camera zoom unlock"):Set(false)
  check("zoom restored", w.me.CameraMaxZoomDistance == 128 and w.me.CameraMinZoomDistance == 0.5 and w.me.CameraMode == w.Enum.CameraMode.LockFirstPerson)
  w.control("Low graphics"):Set(true)
  check("low graphics set", w.rendering.QualityLevel == w.Enum.QualityLevel.Level01)
  w.control("Low graphics"):Set(false)
  check("low graphics restored", w.rendering.QualityLevel == w.Enum.QualityLevel.Automatic)
 end)

 -- 13. anti-AFK, and a feature that cannot start must switch itself back off
 scenario("anti afk", {}, function(w)
  w.control("Anti-AFK"):Set(true)
  w.data(w.me).events.Idled:Fire(1200)
  local captured, clicked = false, false
  for _, call in ipairs(w.calls) do
   if call[1] == "CaptureController" then captured = true end
   if call[1] == "ClickButton2" then clicked = true end
  end
  check("anti-afk answers the idle event", captured and clicked)
  w.control("Anti-AFK"):Set(false)
  check("anti-afk disconnects", w.liveConnections() == 0)
 end)
 scenario("anti afk without VirtualUser", {noVirtualUser = true}, function(w)
  local control = w.control("Anti-AFK")
  control:Set(true)
  check("a feature that cannot start flips its switch back off", control:Get() == false)
  check("a failed start is reported", #w.notifications > 0 and w.notifications[#w.notifications].Type == "error")
  check("a failed start leaves no connections", w.liveConnections() == 0)
 end)

 -- 14. players, servers, utility buttons
 scenario("utility", {}, function(w)
  local V3 = w.V3
  local friend = w.addPlayer("FriendlyUser", {display = "Sunny", position = V3.new(100, 5, 50)})
  local nameInput = w.control("Player name (press Enter)")
  nameInput.value = "sunny"
  w.control("Go to player").props.Callback()
  local p = w.me.Character:FindFirstChild("HumanoidRootPart").CFrame.Position
  check("go to player by display name", p.X == 100 and p.Z == 50 and p.Y == 8, p.X .. "," .. p.Y .. "," .. p.Z)
  nameInput.value = "friendly"
  w.data(w.me.Character:FindFirstChild("HumanoidRootPart")).props.CFrame = w.CF.new(V3.new(0, 5, 0))
  w.control("Go to player").props.Callback()
  check("go to player by name prefix", w.me.Character:FindFirstChild("HumanoidRootPart").CFrame.Position.X == 100)
  nameInput.value = "nobody"
  local notices = #w.notifications
  w.control("Go to player").props.Callback()
  check("go to player reports a miss", #w.notifications == notices + 1 and w.notifications[#w.notifications].Type == "warning")
  nameInput.value = "friendly"
  w.control("Spectate player").props.Callback()
  check("spectate sets the camera subject", w.camera.CameraSubject == friend.Character:FindFirstChildOfClass("Humanoid"))
  w.control("Stop spectating").props.Callback()
  check("stop spectating restores the camera", w.camera.CameraSubject == w.me.Character:FindFirstChildOfClass("Humanoid"))
  w.control("Reset character").props.Callback()
  check("reset kills the character", w.me.Character:FindFirstChildOfClass("Humanoid").Health == 0)
  w.control("Rejoin this server").props.Callback()
  check("rejoin targets the current server", w.teleports[1] and w.teleports[1].jobId == "job-current" and w.teleports[1].placeId == 123)
  w.control("Copy rejoin script").props.Callback()
  check("copy puts a rejoin script on the clipboard", w.clipboard and w.clipboard:find("job%-current") ~= nil, w.clipboard)
 end)
 scenario("server hop", {}, function(w)
  w.serverList = "stub"
  w.jsonDecode = function()
   return {data = {
    {id = "job-current", playing = 3, maxPlayers = 10},
    {id = "job-full", playing = 9, maxPlayers = 10},
    {id = "job-ok", playing = 2, maxPlayers = 10},
    {id = "job-bad-row"}, "junk",
   }}
  end
  w.control("Hop to another public server").props.Callback()
  check("hop requested the public server list", w.httpLog[#w.httpLog]:find("games.roblox.com/v1/games/123/servers/Public", 1, true) ~= nil)
  check("hop picks a different server with free slots", w.teleports[1] and w.teleports[1].jobId == "job-ok", w.teleports[1] and w.teleports[1].jobId)
  w.teleports = {}
  w.jsonDecode = function() return {data = {{id = "job-current", playing = 1, maxPlayers = 10}}} end
  w.control("Hop to another public server").props.Callback()
  check("hop with no candidate teleports nowhere and warns", #w.teleports == 0 and w.notifications[#w.notifications].Type == "warning")
  w.jsonDecode = function() return "not a table" end
  w.control("Hop to another public server").props.Callback()
  check("hop survives a malformed server list", #w.teleports == 0 and w.notifications[#w.notifications].Type == "error")
 end)

 -- 15. read-only inspection buttons never throw
 scenario("inspect buttons", {}, function(w)
  local V3 = w.V3
  local stats = w.makeInstance("Folder", "leaderstats", w.me)
  local cash = w.makeInstance("IntValue", "Cash", stats)
  w.data(cash).props.Value = 42
  local prompt = w.makeInstance("ProximityPrompt", "Pick", w.newPart("Chest", V3.new(5, 5, 0)))
  w.data(prompt).props.ActionText = "Open"
  for _, text in ipairs({"Game & Server Info", "Player Stats", "Character Status", "Nearby Prompts"}) do
   local before = #w.notifications
   local ok, err = pcall(w.control(text).props.Callback)
   check("inspect button runs: " .. text, ok, err)
   check("inspect button reports: " .. text, #w.notifications == before + 1)
  end
  check("player stats shows the value", w.notifications[#w.notifications - 2].Text:find("Cash: 42") ~= nil, w.notifications[#w.notifications - 2].Text)
  check("nearby prompts finds the prompt", w.notifications[#w.notifications].Text:find("Open") ~= nil, w.notifications[#w.notifications].Text)
 end)

 -- 16. unload restores everything, leaves no connections, and a rerun replaces the old copy
 scenario("unload", {gethui = true}, function(w)
  local V3 = w.V3
  w.addPlayer("Other", {position = V3.new(20, 5, 0)})
  local hum = w.me.Character:FindFirstChildOfClass("Humanoid")
  for _, text in ipairs({"Walk speed", "Jump power", "Infinite jump", "Custom gravity", "Fly (move stick/WASD, Space/E up, Shift/Q down; camera pitch steers)",
    "Noclip", "Click teleport (Ctrl+Click or tap in world)", "Player ESP", "Fullbright", "Custom field of view", "Camera zoom unlock",
    "Aim assist", "Anti-AFK", "Low graphics",
    "Auto prompts (collect, sell, open, claim)", "Instant prompts (no hold time)", "Auto click detectors", "Auto touch pickups",
    "Go to nearest target when none in range"}) do w.control(text):Set(true) end
  w.heartbeat(0.6)
  w.stepped(0.016)
  check("everything on creates live connections", w.liveConnections() > 5, w.liveConnections())
  local unload = w.genv.SnowyStudiosUnload
  unload()
  check("unload destroys the window", w.window.destroyed == true)
  check("unload clears the hook", w.genv.SnowyStudiosUnload == nil)
  check("unload disconnects everything", w.liveConnections() == 0, w.liveConnections())
  check("unload unbinds render steps", next(w.bound) == nil)
  check("unload restores walk speed", hum.WalkSpeed == 16, hum.WalkSpeed)
  check("unload restores gravity", w.workspace.Gravity == 196.2)
  check("unload restores lighting", w.lighting.Brightness == 1)
  check("unload restores fov", w.camera.FieldOfView == 70)
  check("unload restores zoom", w.me.CameraMaxZoomDistance == 128)
  check("unload restores collisions", w.me.Character:FindFirstChild("HumanoidRootPart").CanCollide == true)
  check("unload removes fly movers", w.me.Character:FindFirstChild("HumanoidRootPart"):FindFirstChild("UT_FlyVelocity") == nil)
  check("unload removes ESP objects", w.hui:FindFirstChildOfClass("Folder") == nil)
  check("unload removes the aim circle", w.circle == nil or w.circle.removed == true)
  check("unload restores quality", w.rendering.QualityLevel == w.Enum.QualityLevel.Automatic)
  unload() -- idempotent
  check("a second unload is harmless", w.window.destroyed == true)
 end)

 -- 16b. automation through the game's own interaction points
 local function countFired(w, kind, inst)
  local n = 0
  for _, e in ipairs(w.fired) do if e[1] == kind and (inst == nil or e[2] == inst) then n = n + 1 end end
  return n
 end
 local function prompt(w, partName, pos, action)
  local part = w.newPart(partName, pos)
  local p = w.makeInstance("ProximityPrompt", "Prompt", part)
  w.data(p).props.ActionText = action
  return p, part
 end
 local AUTO_PROMPTS = "Auto prompts (collect, sell, open, claim)"
 local KEYWORDS = "Target keywords, comma separated (press Enter)"
 scenario("automation", {}, function(w)
  local V3 = w.V3
  local near = prompt(w, "CoinBox", V3.new(5, 5, 0), "Collect Coins")
  local robux = prompt(w, "Shop", V3.new(6, 5, 0), "Buy with Robux")
  local far = prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  local off = prompt(w, "Off", V3.new(4, 5, 0), "Collect")
  w.data(off).props.Enabled = false
  w.control(AUTO_PROMPTS):Set(true)
  w.heartbeat(0.4)
  check("auto prompts fires a nearby prompt", countFired(w, "prompt", near) == 1, countFired(w, "prompt", near))
  check("auto prompts skips Robux prompts", countFired(w, "prompt", robux) == 0)
  check("auto prompts skips out-of-range prompts", countFired(w, "prompt", far) == 0)
  check("auto prompts skips disabled prompts", countFired(w, "prompt", off) == 0)
  w.heartbeat(0.1)
  check("auto prompts respects the interval", countFired(w, "prompt", near) == 1)
  local late = prompt(w, "Late", V3.new(7, 5, 0), "Open")
  w.heartbeat(0.4)
  check("auto prompts picks up prompts added later", countFired(w, "prompt", late) == 1)
  w.control(KEYWORDS).props.Callback("sell, EGG")
  w.control("Automation range"):Set(150)
  w.heartbeat(0.4)
  check("keyword filter reaches a far matching prompt", countFired(w, "prompt", far) == 1, countFired(w, "prompt", far))
  check("keyword filter drops non-matching prompts", countFired(w, "prompt", near) == 2 and countFired(w, "prompt", late) == 1,
    countFired(w, "prompt", near) .. "/" .. countFired(w, "prompt", late))
  w.control(AUTO_PROMPTS):Set(false)
  local total = #w.fired
  w.heartbeat(1)
  check("auto prompts stops when switched off", #w.fired == total)
  check("auto prompts leaves no connections", w.liveConnections() == 0, w.liveConnections())

  w.control(KEYWORDS).props.Callback("")
  w.control("Instant prompts (no hold time)"):Set(true)
  w.heartbeat(0.4)
  check("instant prompts removes hold time", w.data(near).props.HoldDuration == 0)
  check("instant prompts still skips Robux prompts", w.data(robux).props.HoldDuration == 1)
  w.control("Instant prompts (no hold time)"):Set(false)
  check("instant prompts restores hold time", w.data(near).props.HoldDuration == 1)

  local door = w.newPart("Door", V3.new(8, 5, 0))
  local cd = w.makeInstance("ClickDetector", "Click", door)
  local coin = w.newPart("Coin", V3.new(3, 5, 0))
  w.makeInstance("TouchTransmitter", "TouchInterest", coin)
  w.control("Automation range"):Set(15)
  w.control("Auto click detectors"):Set(true)
  w.heartbeat(0.4)
  check("auto click fires a nearby detector", countFired(w, "click", cd) == 1)
  w.control("Auto click detectors"):Set(false)
  w.control("Auto touch pickups"):Set(true)
  w.heartbeat(0.4)
  local began, ended = 0, 0
  for _, e in ipairs(w.fired) do
   if e[1] == "touch" and e[2] == coin then
    if e[3] == 0 then began = began + 1 else ended = ended + 1 end
   end
  end
  check("auto touch begins and ends contact", began == 1 and ended == 1, began .. "/" .. ended)
  w.control("Auto touch pickups"):Set(false)
  check("automation toggles leave no connections", w.liveConnections() == 0, w.liveConnections())
 end)
 scenario("seek", {}, function(w)
  local V3 = w.V3
  prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  w.control("Go to nearest target when none in range"):Set(true)
  w.heartbeat(1.2) -- the seek tick picks the target and starts the glide
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  check("seek does not jump to a far target", root.CFrame.Position.X == 0, root.CFrame.Position.X)
  w.heartbeat(1 / 30)
  local first = root.CFrame.Position.X
  check("seek moves one small step per frame", first > 0 and first <= 5.01, first)
  for _ = 1, 40 do w.heartbeat(1 / 30) end
  local p = root.CFrame.Position
  check("seek ends next to a target out of range", math.abs(p.X - 100) < 0.6 and math.abs(p.Y - 8) < 0.6, p.X .. "," .. p.Y)
  w.data(root).props.CFrame = w.CF.new(V3.new(98, 5, 0))
  w.heartbeat(1.2)
  check("seek stays put when a target is in range", root.CFrame.Position.X == 98)
  w.control("Go to nearest target when none in range"):Set(false)
  check("seek leaves no connections", w.liveConnections() == 0)
 end)
 scenario("travel follows the path in small steps", {pathfinding = true}, function(w)
  local V3 = w.V3
  prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  w.pathWaypoints = function(a, b) return {a, V3.new(40, 5, 60), b} end -- a detour around something
  w.control("Go to nearest target when none in range"):Set(true)
  w.heartbeat(1.2)
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  local maxZ, maxStep, last = 0, 0, root.CFrame.Position
  for _ = 1, 120 do
   w.heartbeat(1 / 30)
   local now = root.CFrame.Position
   maxZ = math.max(maxZ, now.Z)
   maxStep = math.max(maxStep, (now - last).Magnitude)
   last = now
  end
  check("travel went around by the waypoint", maxZ >= 55, maxZ)
  check("travel never stepped more than speed * dt", maxStep <= 5.01, maxStep)
  check("travel arrived next to the target", math.abs(last.X - 100) < 0.6 and math.abs(last.Z) < 0.6, last.X .. "," .. last.Z)
  w.control("Go to nearest target when none in range"):Set(false)
  check("path travel leaves no connections", w.liveConnections() == 0)
 end)
 scenario("a long frame does not make the glide jump", {pathfinding = true}, function(w)
  local V3 = w.V3
  prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  w.control("Go to nearest target when none in range"):Set(true)
  w.heartbeat(1.2)
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  w.heartbeat(1.5) -- a frame that lasted 1.5 s (a hitch)
  check("one slow frame moves at most speed / 30", root.CFrame.Position.X <= 5.01, root.CFrame.Position.X)
 end)
 scenario("travel stops when the feature is switched off", {pathfinding = true}, function(w)
  local V3 = w.V3
  prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  w.control("Go to nearest target when none in range"):Set(true)
  w.heartbeat(1.2)
  for _ = 1, 5 do w.heartbeat(1 / 30) end
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  w.control("Go to nearest target when none in range"):Set(false)
  local stopped = root.CFrame.Position.X
  for _ = 1, 20 do w.heartbeat(1 / 30) end
  check("a glide stops where it was when the feature goes off", root.CFrame.Position.X == stopped and stopped > 0, stopped)
  check("the stopped glide leaves no connections", w.liveConnections() == 0, w.liveConnections())
 end)
 scenario("travel can still teleport when asked", {}, function(w)
  local V3 = w.V3
  prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  w.control("Teleport instead of gliding (servers that check position revert it)"):Set(true)
  w.control("Go to nearest target when none in range"):Set(true)
  w.heartbeat(1.2)
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  check("teleport mode jumps at once", root.CFrame.Position.X == 100, root.CFrame.Position.X)
 end)
 scenario("travel gives up when it cannot get closer", {}, function(w)
  local V3 = w.V3
  prompt(w, "SellPad", V3.new(100, 5, 0), "Sell")
  w.control("Go to nearest target when none in range"):Set(true)
  local baseline = w.liveConnections() -- the feature's own listeners, no glide yet
  w.heartbeat(1.2)
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  check("the glide adds one connection", w.liveConnections() == baseline + 1, w.liveConnections())
  -- something holds the body: every frame its position is put back
  local held = root.CFrame.Position
  local before = os.clock()
  while os.clock() - before < 1.7 do
   w.data(root).props.CFrame = w.CF.new(held)
   w.heartbeat(1 / 30)
  end
  w.data(root).props.CFrame = w.CF.new(held)
  w.heartbeat(1 / 30)
  check("a held body ends the glide instead of pushing forever", w.liveConnections() == baseline, w.liveConnections())
 end)
 scenario("automation without executor functions", {noFire = true}, function(w)
  for _, text in ipairs({AUTO_PROMPTS, "Auto click detectors", "Auto touch pickups"}) do
   local c = w.control(text)
   c:Set(true)
   check("missing executor function switches off: " .. text, c:Get() == false)
  end
  check("missing function is reported", w.notifications[#w.notifications].Type == "error")
  check("missing function leaves no connections", w.liveConnections() == 0, w.liveConnections())
 end)

 -- 17. library failure is reported, nothing is left behind
 scenario("library unavailable", {libraryFails = true}, function(w)
  check("failed UI load leaves no hook behind", w.genv.SnowyStudiosUnload == nil)
  check("failed UI load builds no controls", #w.controls == 0)
  check("failed UI load warns", w.warnings and w.warnings[#w.warnings]:find("startup failed") ~= nil, w.warnings and w.warnings[#w.warnings])
 end)

 return {checks = checks, failures = failures}
end
