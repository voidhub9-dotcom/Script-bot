-- A small, realistic collect/sell/upgrade game for exercising the learning pipeline in roblox_sim.lua.
-- Returns build(Sim, toolkitSource) -> world. Everything the "game" does is in the effects wired below.
return function(Sim, toolkitSource, extraConfig)
 local config = {gethui = true}
 for key, value in pairs(extraConfig or {}) do config[key] = value end
 local world = Sim.new(toolkitSource or "return", config)
 local V3 = world.V3
 local mk, data = world.makeInstance, world.data
 local me = world.me

 local stats = mk("Folder", "leaderstats", me)
 local cash = mk("IntValue", "Cash", stats)
 data(cash).props.Value = 100
 local gems = mk("IntValue", "Gems", stats)
 local function addTo(value, n) value.Value = value.Value + n end

 local remotes = mk("Folder", "Remotes", world.replicatedStorage)
 local collectRemote = mk("RemoteEvent", "CollectCoin", remotes)
 local sellRemote = mk("RemoteEvent", "SellAll", remotes)
 local idleRemote = mk("RemoteEvent", "AnalyticsPing", remotes)
 world.remoteEffects[collectRemote] = function(kind, amount) if kind == "Coin" then addTo(cash, amount) end end
 world.remoteEffects[sellRemote] = function() cash.Value = 0 end
 world.onWait = function() idleRemote:FireServer("tick") end -- background noise the probe must subtract

 local function prompt(partName, pos, action, parent)
  local part = world.newPart(partName, pos, parent)
  local p = mk("ProximityPrompt", "Prompt", part)
  data(p).props.ActionText = action
  return p, part
 end
 local coinPrompt = prompt("CoinBox", V3.new(20, 5, 0), "Collect Coins")
 local sellPrompt = prompt("SellPad", V3.new(-30, 5, 10), "Sell")
 local shopPrompt = prompt("SwordShop", V3.new(0, 5, 40), "Buy Sword")
 local vipPrompt = prompt("VipDoor", V3.new(0, 5, -40), "VIP Pass")
 world.promptEffects[coinPrompt] = function() collectRemote:FireServer("Coin", 5) end
 world.promptEffects[sellPrompt] = function() sellRemote:FireServer() end
 world.promptEffects[shopPrompt] = function() world.shopFired = true end
 world.promptEffects[vipPrompt] = function() world.vipFired = true end

 -- two sibling parts with the same name: their path cannot address them uniquely
 local dupFolder = mk("Folder", "Dup", world.workspace)
 local dupA = world.newPart("Coin", V3.new(8, 5, -8), dupFolder)
 local dupB = world.newPart("Coin", V3.new(9, 5, -9), dupFolder)
 world.dupPrompts, world.dupFolder = {}, dupFolder
 for _, part in ipairs({dupA, dupB}) do
  local dp = mk("ProximityPrompt", "Prompt", part)
  data(dp).props.ActionText = "Collect"
  world.dupPrompts[#world.dupPrompts + 1] = dp
 end
 local lever = world.newPart("Lever", V3.new(10, 5, 10))
 mk("ClickDetector", "Click", lever)
 local gem = world.newPart("GemPickup", V3.new(5, 5, 5))
 mk("TouchTransmitter", "TouchInterest", gem)
 mk("SpawnLocation", "Spawn", world.workspace)

 local zombieModel = mk("Model", "Zombie1", world.workspace)
 local zombieHum = mk("Humanoid", "Humanoid", zombieModel)
 data(zombieHum).props.Health, data(zombieHum).props.MaxHealth = 80, 80
 local zroot = mk("Part", "HumanoidRootPart", zombieModel)
 data(zroot).props.CFrame = world.CF.new(V3.new(50, 5, 50))
 data(zombieModel).props.PrimaryPart = zroot

 local backpack = mk("Backpack", "Backpack", me)
 world.sword = mk("Tool", "Sword", backpack)

 local gui = mk("PlayerGui", "PlayerGui", me)
 local screen = mk("ScreenGui", "Main", gui)
 local upgrade = mk("TextButton", "UpgradeBtn", screen)
 data(upgrade).props.Text = "Upgrade Speed"
 local claim = mk("TextButton", "ClaimDaily", screen)
 data(claim).props.Text = "Claim Reward"
 local label = mk("TextLabel", "CashLabel", screen)
 data(label).props.Text = "Cash: 100"
 data(claim).events.MouseButton1Click:Connect(function() addTo(gems, 1) world.claimed = (world.claimed or 0) + 1 end)
 data(upgrade).events.MouseButton1Click:Connect(function() world.upgraded = (world.upgraded or 0) + 1 end)

 -- Optional extras for the depth tests: client scripts, a closed shop window, a bindable, a seat, a crowd of
 -- decorative prompts and traffic that only exists while the learner is observing.
 function world.addDepth()
  local scriptsFolder = mk("Folder", "PlayerScripts", me)
  local function script(class, name, source)
   local s = mk(class, name, scriptsFolder)
   world.scriptSources[s] = source
   return s
  end
  script("LocalScript", "ShopClient", table.concat({
   'local v_u_5 = game.ReplicatedStorage:WaitForChild("CollectCoin")',
   'local v_u_6 = game:GetService("ReplicatedStorage").Remotes.SellAll',
   'v_u_5:FireServer("Coin", 5)',
   'local ok = v_u_6:InvokeServer()',
   'ReplicatedStorage:WaitForChild("ClaimDaily"):FireServer(1)',
   'game.ReplicatedStorage.Remotes.AnalyticsPing:FireServer("tick")',
   'v_u_77:FireServer(v90, v145)',
   'game.ReplicatedStorage.Remotes.CollectCoin.OnClientEvent:Connect(function(...) end)',
   'v_u_5:FireServer("Coin", 5)',
  }, "\n"))
  script("ModuleScript", "Util", "return {}\n-- nothing to find here\n")
  local sg = mk("ScreenGui", "ShopUI", gui)
  data(sg).props.Enabled = false
  for _, text in ipairs({"Wooden Sword", "50 Coins", "Iron Shield", "120 Coins"}) do
   local label = mk("TextLabel", "Row", sg)
   data(label).props.Text = text
  end
  mk("BindableEvent", "UiPing", world.replicatedStorage)
  local seat = mk("Seat", "Bench", world.workspace)
  data(seat).props.CFrame = world.CF.new(V3.new(12, 2, 12))
  local onWait = world.onWait
  world.onWait = function()
   if onWait then onWait() end
   local P = world.genv.SBProfileV1
   if P and P.state == "observing" then
    collectRemote:FireServer("Coin", 9)
    world.services.ProximityPromptService.PromptTriggered:Fire(coinPrompt, me)
   end
  end
 end
 -- a second pickup with the same label as CoinBox: the probe fires one prompt per label, so only the
 -- observation sweep reaches this copy
 function world.addSecondCoin()
  local p2 = prompt("CoinBox2", V3.new(25, 5, 4), "Collect Coins")
  world.promptEffects[p2] = function() collectRemote:FireServer("Coin", 5) end
  return p2
 end
 -- lobby controls that leave the current place: the learner must never press them
 function world.addQueueControls()
  local qp = mk("TextButton", "QuickPlayBtn", screen)
  data(qp).props.Text = "Quick Play"
  data(qp).events.MouseButton1Click:Connect(function() world.queued = (world.queued or 0) + 1 end)
  local play = mk("TextButton", "PlayBtn", screen)
  data(play).props.Text = "Play"
  data(play).events.MouseButton1Click:Connect(function() world.queued = (world.queued or 0) + 1 end)
  local pp, ppart = prompt("QueuePad", V3.new(3, 5, 3), "Join")
  world.promptEffects[pp] = function() world.queued = (world.queued or 0) + 1 end
  local pp2 = prompt("QueuePad2", V3.new(4, 5, 4), "Quick Play")
  world.promptEffects[pp2] = function() world.queued = (world.queued or 0) + 1 end
 end
 -- a pad whose handler teleports the player to another place, behind a harmless-looking label
 function world.addTeleportPad()
  local part = world.newPart("Pad", V3.new(6, 5, 6))
  local cd = mk("ClickDetector", "ClickDetector", part)
  local pp = prompt("MysteryDoor", V3.new(7, 5, 7), "Open")
  world.promptEffects[pp] = function()
   world.services.TeleportService:Teleport(123, me)
  end
  local pp2 = prompt("TravelPad", V3.new(8, 5, 8), "Step")
  world.promptEffects[pp2] = function() world.services.TeleportService:TeleportToPlaceInstance(123, "job", me) end
  return pp, pp2
 end
 -- a movement remote that fires on its own during the probe, like a head/look update
 function world.addLookNoise()
  local look = mk("RemoteEvent", "HeadLook", world.replicatedStorage:FindFirstChild("Remotes") or world.replicatedStorage)
  local previous = world.onWait
  world.onWait = function()
   if previous then previous() end
   local P = world.genv.SBProfileV1
   if P and P.state == "probing" and #world.fired > 0 then look:FireServer(1, 2) end -- absent from the idle baseline
  end
 end
 function world.addCrowd(count)
  for i = 1, count do
   local part = world.newPart("Decor" .. i, V3.new(i % 50, 5, math.floor(i / 50)))
   local p = mk("ProximityPrompt", "Prompt", part)
   data(p).props.ActionText, data(p).props.ObjectText = "", ""
  end
 end
 world.cash, world.gems, world.coinPrompt, world.sellPrompt = cash, gems, coinPrompt, sellPrompt
 world.collectRemote, world.sellRemote, world.zombie = collectRemote, sellRemote, zombieModel
 return world
end
