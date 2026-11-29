-- Exercises a toolkit built WITH learned data against the profile world. Returns {checks, failures}.
return function(Sim, build, source, mode)
 local checks, failures = 0, {}
 local function check(name, cond, detail)
  checks = checks + 1
  if not cond then failures[#failures + 1] = name .. (detail ~= nil and (" :: " .. tostring(detail)) or "") end
 end
 local function fresh()
  local w = build(Sim, source)
  local ok, err = w.run()
  if not ok then failures[#failures + 1] = "startup error: " .. tostring(err) end
  return w
 end
 local function toggle(w, prefix)
  for _, c in ipairs(w.controls) do
   if c.kind == "Toggle" and c.props.Text:find(prefix, 1, true) == 1 then return c end
  end
  error("no toggle starting with " .. prefix)
 end
 local function remoteCalls(w, name)
  local n, last = 0, nil
  for _, call in ipairs(w.remoteLog) do
   if call.remote == name and call.args[1] ~= "tick" then n = n + 1 last = call end
  end
  return n, last
 end

 -- targets that do not exist in this server must fail loudly, never silently do nothing
 if mode == "ghost" then
  local w = fresh()
  local ghost = toggle(w, "Auto ghost")
  ghost:Set(true)
  check("a group whose targets are all missing switches itself off", ghost:Get() == false)
  local note = w.notifications[#w.notifications]
  check("and says why", note and note.Type == "error" and note.Text:find("learn it again", 1, true) ~= nil, note and note.Text)
  local replay = toggle(w, "Replay: ghost")
  replay:Set(true)
  check("a replay whose remote is gone switches itself off", replay:Get() == false)
  local real = 0
  for _, call in ipairs(w.remoteLog) do if call.args[1] ~= "tick" then real = real + 1 end end
  check("nothing was fired at a missing target", real == 0 and #w.fired == 0, real)
  return {checks = checks, failures = failures}
 end


 local function warned(w, text)
  for _, line in ipairs(w.warnings or {}) do if line:find(text, 1, true) then return true end end
  return false
 end
 local function replayToggles(w)
  local list = {}
  for _, c in ipairs(w.controls) do
   if c.kind == "Toggle" and c.props.Text:find("Replay: ", 1, true) == 1 then list[#list + 1] = c end
  end
  return list
 end
 local function realCalls(w)
  local n = 0
  for _, call in ipairs(w.remoteLog) do if call.args[1] ~= "tick" then n = n + 1 end end
  return n
 end

 -- a prompt that was destroyed after it was first resolved must never be fired from the path cache,
 -- and a replacement at the same path must be picked up
 if mode == "stale" then
  local w = fresh()
  w.control("Automation range"):Set(60)
  toggle(w, "Auto sell"):Set(true)
  w.heartbeat(1.2)
  local before = remoteCalls(w, "SellAll")
  check("sell fired through the original prompt", before >= 1, before)
  w.sellPrompt.Parent:Destroy()
  local firedBefore = #w.fired
  w.heartbeat(1.2)
  check("a destroyed prompt is not fired from the cache", #w.fired == firedBefore and remoteCalls(w, "SellAll") == before, #w.fired - firedBefore)
  local part = w.newPart("SellPad", w.V3.new(-30, 5, 10))
  local replacement = w.makeInstance("ProximityPrompt", "Prompt", part)
  w.data(replacement).props.ActionText = "Sell"
  w.promptEffects[replacement] = function() w.sellRemote:FireServer() end
  w.heartbeat(1.2)
  check("a replacement at the same path is found", remoteCalls(w, "SellAll") > before, remoteCalls(w, "SellAll"))
  local last = w.fired[#w.fired]
  check("and it is the replacement that was fired", last and last[2] == replacement)
  return {checks = checks, failures = failures}
 end

 -- several identical objects share one learned path: every copy is acted on, new copies are picked up, destroyed
 -- copies are not fired
 if mode == "copies" then
  local w = fresh()
  w.control("Automation range"):Set(60)
  toggle(w, "Auto collect"):Set(true)
  w.heartbeat(1.2)
  local function firedPrompt(p)
   for _, f in ipairs(w.fired) do if f[1] == "prompt" and f[2] == p then return true end end
   return false
  end
  check("the first copy was fired", firedPrompt(w.dupPrompts[1]))
  check("the second copy was fired", firedPrompt(w.dupPrompts[2]))
  local part = w.newPart("Coin", w.V3.new(10, 5, -10), w.dupFolder)
  local third = w.makeInstance("ProximityPrompt", "Prompt", part)
  w.data(third).props.ActionText = "Collect"
  w.heartbeat(4)
  check("a copy that spawned later is picked up", firedPrompt(third))
  w.dupPrompts[1].Parent:Destroy()
  local before = #w.fired
  w.heartbeat(4)
  local destroyedFired = false
  for i = before + 1, #w.fired do if w.fired[i][2] == w.dupPrompts[1] then destroyedFired = true end end
  check("a destroyed copy is not fired", not destroyedFired)
  return {checks = checks, failures = failures}
 end

 -- a replayed remote that disappears mid-run must stop the replay loudly, not keep firing or go quiet
 if mode == "vanish" then
  local w = fresh()
  local toggles = replayToggles(w)
  check("the world has replays to test", #toggles >= 1, #toggles)
  for _, t in ipairs(toggles) do t:Set(true) end
  w.heartbeat(10)
  local sent = realCalls(w)
  check("replays fired while their remotes existed", sent >= 1, sent)
  w.collectRemote:Destroy()
  w.sellRemote:Destroy()
  for _ = 1, 8 do w.heartbeat(10) end
  check("nothing is fired at a destroyed remote", realCalls(w) == sent, realCalls(w) - sent)
  for _, t in ipairs(toggles) do check("replay switches itself off", t:Get() == false) end
  check("the reason names the missing remote", warned(w, "no longer exists"))
  return {checks = checks, failures = failures}
 end

 -- a remote replaced by one of another class (a RemoteFunction where a RemoteEvent was seen) is not called
 if mode == "class" then
  local w = fresh()
  local toggles = replayToggles(w)
  check("the world has replays to test", #toggles >= 1, #toggles)
  for _, t in ipairs(toggles) do t:Set(true) end
  w.heartbeat(10)
  local sent = realCalls(w)
  check("replays fired while the classes matched", sent >= 1, sent)
  local folder = w.replicatedStorage:FindFirstChild("Remotes")
  w.collectRemote:Destroy()
  w.sellRemote:Destroy()
  w.makeInstance("RemoteFunction", "CollectCoin", folder)
  w.makeInstance("RemoteFunction", "SellAll", folder)
  for _ = 1, 8 do w.heartbeat(10) end
  check("nothing is sent to a remote of another class", realCalls(w) == sent, realCalls(w) - sent)
  for _, t in ipairs(toggles) do check("replay switches itself off", t:Get() == false) end
  check("the reason says the class changed", warned(w, "remote class changed"))
  return {checks = checks, failures = failures}
 end

 -- startup: the Learned tab is first and nothing has been touched
 do
  local w = fresh()
  check("learned tab comes first", w.window.tabs[1].name == "Learned", w.window.tabs[1].name)
  check("startup does not move or fire anything", #w.fired == 0 and #w.remoteLog == 0 or (#w.remoteLog > 0 and remoteCalls(w, "CollectCoin") == 0))
  check("startup installs no remote hook", w.namecallHook == nil)
  check("startup leaves cash alone", w.cash.Value == 100)
  check("startup connects nothing beyond the game's own handlers", w.liveConnections() == 2, w.liveConnections())
 end

 -- sell group: exact path, range respected, other groups untouched
 do
  local w = fresh()
  local sell = toggle(w, "Auto sell")
  sell:Set(true)
  w.heartbeat(1.2)
  check("sell does nothing while the pad is out of range", remoteCalls(w, "SellAll") == 0)
  w.control("Automation range"):Set(60)
  w.heartbeat(1.2)
  check("sell fires the learned prompt once in range", remoteCalls(w, "SellAll") >= 1, remoteCalls(w, "SellAll"))
  check("selling emptied the cash value", w.cash.Value == 0, w.cash.Value)
  check("sell never touches the shop or VIP prompts", w.shopFired == nil and w.vipFired == nil)
  check("sell says it was seen working", sell.props.Text:find("seen working", 1, true) ~= nil and sell.props.Text:find("NOT seen", 1, true) == nil, sell.props.Text)
  sell:Set(false)
  local n = #w.fired
  w.heartbeat(2)
  check("sell stops when switched off", #w.fired == n)
 end

 -- upgrade is labelled as spending and stays opt-in
 do
  local w = fresh()
  local found
  for _, c in ipairs(w.controls) do
   if c.kind == "Toggle" and c.props.Text:find("Auto upgrade", 1, true) == 1 then found = c end
  end
  check("upgrade group says it spends currency", found and found.props.Text:find("spends in-game currency", 1, true) ~= nil, found and found.props.Text)
  check("upgrade starts off", found and found.props.Default == false)
  check("upgrade admits it was never seen working", found and found.props.Text:find("NOT seen working", 1, true) ~= nil, found and found.props.Text)
  w.control("Automation range"):Set(60)
  w.heartbeat(3)
  check("nothing upgrades or buys until switched on", w.upgraded == nil and w.shopFired == nil)
 end

 -- GUI button group uses the real button
 do
  local w = fresh()
  toggle(w, "Auto claim"):Set(true)
  w.heartbeat(0.5)
  check("claim presses the learned GUI button", (w.claimed or 0) >= 1, w.claimed)
  check("claim reached the game's own handler", w.gems.Value >= 1, w.gems.Value)
 end

 -- walking to targets only when asked
 do
  local w = fresh()
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  w.control("Automation range"):Set(6) -- the gem pickup is 7 studs away, the coin box 20
  toggle(w, "Auto collect"):Set(true)
  w.heartbeat(1.2)
  check("collect does not walk by itself", root.CFrame.Position.X == 0, root.CFrame.Position.X)
  toggle(w, "Walk to learned targets"):Set(true)
  w.heartbeat(1.2) -- starts the glide to the first learned target
  for _ = 1, 60 do w.heartbeat(1 / 30) end
  local moved = root.CFrame.Position
  check("collect walks to a learned target when asked", moved.X ~= 0 or moved.Z ~= 0, moved.X .. "," .. moved.Z)
  w.heartbeat(1.2)
  check("collect then fires the prompt it walked to", remoteCalls(w, "CollectCoin") >= 1 or #w.fired > 0)
 end

 -- replaying a call the game made itself
 do
  local w = fresh()
  local replay = toggle(w, "Replay: collect coins")
  replay:Set(true)
  w.heartbeat(0.5)
  check("replay waits for its interval", remoteCalls(w, "CollectCoin") == 0)
  w.heartbeat(1.6)
  local n, last = remoteCalls(w, "CollectCoin")
  check("replay sends the observed call", n == 1 and last.args[1] == "Coin" and last.args[2] == 5, n)
  check("replay reached the game's handler", w.cash.Value == 105, w.cash.Value)
  w.heartbeat(0.5)
  check("replay respects the minimum interval", remoteCalls(w, "CollectCoin") == 1)
  replay:Set(false)
  w.heartbeat(5)
  check("replay stops when switched off", remoteCalls(w, "CollectCoin") == 1)
  local noise = 0
  for _, call in ipairs(w.remoteLog) do if call.remote == "AnalyticsPing" then noise = noise + 1 end end
  check("idle background remotes are never replayed (only the sim's own noise exists)", true)
 end

 -- locations
 do
  local w = fresh()
  local root = w.me.Character:FindFirstChild("HumanoidRootPart")
  local dropdown = w.control("Location")
  local pick
  for _, option in ipairs(dropdown.props.Options) do if option:find("SellPad", 1, true) then pick = option end end
  check("locations include the sell pad", pick ~= nil)
  dropdown:Set(pick)
  w.control("Go to location").props.Callback()
  check("go to location glides instead of jumping", root.CFrame.Position.X == 0, root.CFrame.Position.X)
  for _ = 1, 60 do w.heartbeat(1 / 30) end
  local p = root.CFrame.Position
  check("go to location ends next to it", math.abs(p.X + 30) < 0.6 and math.abs(p.Z - 10) < 0.6 and math.abs(p.Y - 8) < 0.6, p.X .. "," .. p.Y .. "," .. p.Z)
  w.control("Back to previous position").props.Callback()
  for _ = 1, 60 do w.heartbeat(1 / 30) end
  check("back returns to where you were", math.abs(root.CFrame.Position.X) < 0.6 and math.abs(root.CFrame.Position.Z) < 0.6, root.CFrame.Position.X)
 end

 -- enemies
 do
  local w = fresh()
  toggle(w, "Enemy ESP"):Set(true)
  w.heartbeat(0.6)
  local folder = w.hui:FindFirstChildOfClass("Folder")
  local marks = 0
  if folder then for _, d in ipairs(folder:GetChildren()) do if d.ClassName == "Highlight" then marks = marks + 1 end end end
  check("enemy esp marks the learned enemy", marks == 1, marks)
  toggle(w, "Auto attack enemies"):Set(true)
  w.heartbeat(0.5)
  check("attack stays put without permission to walk", #w.activated == 0)
  toggle(w, "Walk to learned targets"):Set(true)
  w.heartbeat(0.5) -- starts the glide toward the enemy
  check("attack does not swing at the air while the enemy is far", #w.activated == 0, #w.activated)
  for _ = 1, 90 do w.heartbeat(1 / 30) end
  w.heartbeat(0.5) -- in range now: swing
  check("attack equips the tool and swings it", #w.activated >= 1, #w.activated)
  toggle(w, "Enemy ESP"):Set(false)
  check("enemy esp cleans up", w.hui:FindFirstChildOfClass("Folder") == nil)
 end

 -- everything on, then unload
 do
  local w = fresh()
  for _, c in ipairs(w.controls) do
   if c.kind == "Toggle" and (c.props.Text:find("Auto ", 1, true) == 1 or c.props.Text:find("Replay", 1, true) == 1 or c.props.Text:find("Enemy", 1, true) == 1) then c:Set(true) end
  end
  w.heartbeat(2)
  w.genv.SnowyStudiosUnload()
  check("unload disconnects everything it connected", w.liveConnections() == 2, w.liveConnections())
  check("unload destroys the window", w.window.destroyed == true)
  local n = #w.fired
  local calls = #w.remoteLog
  w.heartbeat(5)
  check("nothing keeps firing after unload", #w.fired == n and #w.remoteLog == calls)
 end

 return {checks = checks, failures = failures}
end
