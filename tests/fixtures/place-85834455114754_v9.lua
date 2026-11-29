-- Snowy Studios QoL Hub for "Bid For An Egg!" (PlaceId 85834455114754)
-- Loads Snowy UI, wires evidenced remotes/leaderstats/GUIs, exposes tunable features.

if getgenv().SnowyStudiosUnload then
	pcall(getgenv().SnowyStudiosUnload)
end

if not game:IsLoaded() then
	game.Loaded:Wait()
end

local HttpGet = game.HttpGet
local loadstring = loadstring
local pcall = pcall
local type = type
local print = print
local warn = warn
local Enum = Enum
local task = task
local RunService = game:GetService("RunService")
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local LocalPlayer = Players.LocalPlayer

-- Load Snowy UI with fallbacks
local lib
local sources = {}
if getgenv().BridgeURL then
	table.insert(sources, getgenv().BridgeURL .. "/snowy.luau")
end
table.insert(sources, "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi")
table.insert(sources, "https://cdn.jsdelivr.net/gh/0x1s2s/Snowy-Ui-Library@main/SnowyUi")

for _, url in ipairs(sources) do
	local ok, res = pcall(function() return HttpGet(game, url) end)
	if ok and res and #res > 0 then
		local ok2, mod = pcall(loadstring(res))
		if ok2 and type(mod) == "table" and type(mod.Window) == "function" then
			lib = mod
			break
		end
	end
end

if not lib then
	warn("Snowy UI failed to load from all sources")
	return
end

-- Resolve evidenced remotes and folders
local Brainrots = ReplicatedStorage:WaitForChild("BrainrotsThings", 5)
local Misc = Brainrots and Brainrots:WaitForChild("Misc", 5)
local Events = Misc and Misc:WaitForChild("Events", 5)
local Tables = Events and Events:WaitForChild("Tables", 5)
local PlayerEvents = Events and Events:WaitForChild("Player", 5)

local Remotes = {}
if Tables then
	Remotes.BidRequest = Tables:FindFirstChild("BidRequest")
	Remotes.BidUpdate = Tables:FindFirstChild("BidUpdate")
	Remotes.BidMatchStarted = Tables:FindFirstChild("BidMatchStarted")
	Remotes.BidResolved = Tables:FindFirstChild("BidResolved")
	Remotes.HiddenBidRequest = Tables:FindFirstChild("HiddenBidRequest")
	Remotes.EnterRequest = Tables:FindFirstChild("EnterRequest")
	Remotes.DecisionRequest = Tables:FindFirstChild("DecisionRequest")
	Remotes.LuckyRollPurchased = Tables:FindFirstChild("LuckyRollPurchased")
	Remotes.LuckyRollQueued = Tables:FindFirstChild("LuckyRollQueued")
	Remotes.LuckyRollStarted = Tables:FindFirstChild("LuckyRollStarted")
	Remotes.LuckyBlockComplete = Tables:FindFirstChild("LuckyBlockComplete")
	Remotes.LuckyScreenBlack = Tables:FindFirstChild("LuckyScreenBlack")
	Remotes.LuckyBlockEvent = Tables:FindFirstChild("LuckyBlockEvent")
	Remotes.WitchedRollStarted = Tables:FindFirstChild("WitchedRollStarted")
	Remotes.WitchedBlockComplete = Tables:FindFirstChild("WitchedBlockComplete")
	Remotes.WitchedScreenBlack = Tables:FindFirstChild("WitchedScreenBlack")
	Remotes.WitchedBlockEvent = Tables:FindFirstChild("WitchedBlockEvent")
	Remotes.SummerRollStarted = Tables:FindFirstChild("SummerRollStarted")
	Remotes.SummerBlockComplete = Tables:FindFirstChild("SummerBlockComplete")
	Remotes.SummerScreenBlack = Tables:FindFirstChild("SummerScreenBlack")
	Remotes.SummerBlockEvent = Tables:FindFirstChild("SummerBlockEvent")
	Remotes.TrophyRollStarted = Tables:FindFirstChild("TrophyRollStarted")
	Remotes.TrophyBlockComplete = Tables:FindFirstChild("TrophyBlockComplete")
	Remotes.TrophyScreenBlack = Tables:FindFirstChild("TrophyScreenBlack")
	Remotes.TrophyBlockEvent = Tables:FindFirstChild("TrophyBlockEvent")
	Remotes.MonsterRollStarted = Tables:FindFirstChild("MonsterRollStarted")
	Remotes.MonsterBlockComplete = Tables:FindFirstChild("MonsterBlockComplete")
	Remotes.MonsterScreenBlack = Tables:FindFirstChild("MonsterScreenBlack")
	Remotes.MonsterBlockEvent = Tables:FindFirstChild("MonsterBlockEvent")
	Remotes.AnimeRollStarted = Tables:FindFirstChild("AnimeRollStarted")
	Remotes.AnimeBlockComplete = Tables:FindFirstChild("AnimeBlockComplete")
	Remotes.AnimeScreenBlack = Tables:FindFirstChild("AnimeScreenBlack")
	Remotes.AnimeBlockEvent = Tables:FindFirstChild("AnimeBlockEvent")
	Remotes.EggRollStarted = Tables:FindFirstChild("EggRollStarted")
	Remotes.EggRollReveal = Tables:FindFirstChild("EggRollReveal")
	Remotes.EggMatchStarted = Tables:FindFirstChild("EggMatchStarted")
	Remotes.RollStarted = Tables:FindFirstChild("RollStarted")
	Remotes.RollReveal = Tables:FindFirstChild("RollReveal")
	Remotes.RollCancelled = Tables:FindFirstChild("RollCancelled")
	Remotes.MatchStarted = Tables:FindFirstChild("MatchStarted")
	Remotes.MatchEnded = Tables:FindFirstChild("MatchEnded")
	Remotes.MatchResolved = Tables:FindFirstChild("MatchResolved")
	Remotes.GetMatchState = Tables:FindFirstChild("GetMatchState")
	Remotes.GetTableMode = Tables:FindFirstChild("GetTableMode")
	Remotes.SetTableMode = Tables:FindFirstChild("SetTableMode")
	Remotes.TableReset = Tables:FindFirstChild("TableReset")
	Remotes.CountdownTick = Tables:FindFirstChild("CountdownTick")
	Remotes.MultiplierInfo = Tables:FindFirstChild("MultiplierInfo")
	Remotes.SpinSequenceUpdate = Tables:FindFirstChild("SpinSequenceUpdate")
	Remotes.PlayersSeated = Tables:FindFirstChild("PlayersSeated")
	Remotes.LuckyRollNotify = Tables:FindFirstChild("LuckyRollNotify")
	Remotes.SpectatorClear = Tables:FindFirstChild("SpectatorClear")
	Remotes.RevealFlash = Tables:FindFirstChild("RevealFlash")
	Remotes.LuckyBoostApplied = Tables:FindFirstChild("LuckyBoostApplied")
end

if PlayerEvents then
	Remotes.MoneyUpdated = PlayerEvents:FindFirstChild("MoneyUpdated")
	Remotes.MoneyBroadcast = PlayerEvents:FindFirstChild("MoneyBroadcast")
	Remotes.CashBoostUpdated = PlayerEvents:FindFirstChild("CashBoostUpdated")
	Remotes.InventoryUpdated = PlayerEvents:FindFirstChild("InventoryUpdated")
	Remotes.InventoryFull = PlayerEvents:FindFirstChild("InventoryFull")
	Remotes.SellItem = PlayerEvents:FindFirstChild("SellItem")
	Remotes.SellAll = PlayerEvents:FindFirstChild("SellAll")
	Remotes.RequestInventory = PlayerEvents:FindFirstChild("RequestInventory")
	Remotes.EquipBrainrot = PlayerEvents:FindFirstChild("EquipBrainrot")
	Remotes.CollectItem = PlayerEvents:FindFirstChild("CollectItem")
	Remotes.EquipChair = PlayerEvents:FindFirstChild("EquipChair")
	Remotes.EquippedChairUpdated = PlayerEvents:FindFirstChild("EquippedChairUpdated")
	Remotes.ToggleFavourite = PlayerEvents:FindFirstChild("ToggleFavourite")
	Remotes.HotbarReorder = PlayerEvents:FindFirstChild("HotbarReorder")
	Remotes.QuickJoin = PlayerEvents:FindFirstChild("QuickJoin")
	Remotes.PurchaseLuckUpgrade = PlayerEvents:FindFirstChild("PurchaseLuckUpgrade")
	Remotes.PurchaseChair = PlayerEvents:FindFirstChild("PurchaseChair")
	Remotes.ChairShopUpdated = PlayerEvents:FindFirstChild("ChairShopUpdated")
	Remotes.PurchaseSpecialChair = PlayerEvents:FindFirstChild("PurchaseSpecialChair")
	Remotes.RebirthRequest = PlayerEvents:FindFirstChild("RebirthRequest")
	Remotes.RebirthUpdated = PlayerEvents:FindFirstChild("RebirthUpdated")
	Remotes.RebirthBroadcast = PlayerEvents:FindFirstChild("RebirthBroadcast")
	Remotes.SkipRebirthRequest = PlayerEvents:FindFirstChild("SkipRebirthRequest")
	Remotes.RebirthTitleUpdated = PlayerEvents:FindFirstChild("RebirthTitleUpdated")
	Remotes.LuckUpdated = PlayerEvents:FindFirstChild("LuckUpdated")
	Remotes.LuckBroadcast = PlayerEvents:FindFirstChild("LuckBroadcast")
	Remotes.StreakUpdated = PlayerEvents:FindFirstChild("StreakUpdated")
	Remotes.StreakBroadcast = PlayerEvents:FindFirstChild("StreakBroadcast")
	Remotes.QuickChat = PlayerEvents:FindFirstChild("QuickChat")
	Remotes.UncollectedUpdated = PlayerEvents:FindFirstChild("UncollectedUpdated")
	Remotes.RequestUncollected = PlayerEvents:FindFirstChild("RequestUncollected")
	Remotes.CollectAll = PlayerEvents:FindFirstChild("CollectAll")
	Remotes.ClaimGroupReward = PlayerEvents:FindFirstChild("ClaimGroupReward")
	Remotes.ClaimOfflineEarnings = PlayerEvents:FindFirstChild("ClaimOfflineEarnings")
	Remotes.Claim10OfflineEarnings = PlayerEvents:FindFirstChild("Claim10OfflineEarnings")
	Remotes.RequestOfflineEarnings = PlayerEvents:FindFirstChild("RequestOfflineEarnings")
	Remotes.RevengePurchased = PlayerEvents:FindFirstChild("RevengePurchased")
	Remotes.GlobalAnnouncement = PlayerEvents:FindFirstChild("GlobalAnnouncement")
end

-- Leaderstats
local leaderstats = LocalPlayer:WaitForChild("leaderstats", 5)
local MoneyStat = leaderstats and leaderstats:FindFirstChild("Money")
local WinsStat = leaderstats and leaderstats:FindFirstChild("Wins")

-- GUI references
local PlayerGui = LocalPlayer:WaitForChild("PlayerGui", 5)
local FullGameGUI = PlayerGui and PlayerGui:FindFirstChild("FullGameGUIV2")
local BidScreenGui = PlayerGui and PlayerGui:FindFirstChild("BidScreen")
local BlindBidChat = PlayerGui and PlayerGui:FindFirstChild("BlindBidChat")
local HiddenBidGui = PlayerGui and PlayerGui:FindFirstChild("HiddenBid")
local CodesFrame = FullGameGUI and FullGameGUI:FindFirstChild("CodesFrame")
local ConfirmFrame = FullGameGUI and FullGameGUI:FindFirstChild("ConfirmFrame")

-- State
local connections = {}
local loops = {}
local flags = {}
local cooldowns = {}

local function safeFire(remote, ...)
	if not remote then return false, "remote nil" end
	local args = {...}
	local ok, err = pcall(function() remote:FireServer(unpack(args)) end)
	return ok, err
end

local function safeInvoke(remote, ...)
	if not remote then return nil, "remote nil" end
	local args = {...}
	local ok, res = pcall(function() return remote:InvokeServer(unpack(args)) end)
	return ok and res or nil, ok and nil or res
end

local function onCooldown(key, cd)
	local now = tick()
	if cooldowns[key] and now - cooldowns[key] < cd then
		return true
	end
	cooldowns[key] = now
	return false
end

local function startLoop(name, interval, fn)
	if loops[name] then return end
	loops[name] = true
	task.spawn(function()
		while loops[name] do
			local ok, err = pcall(fn)
			if not ok then warn(name .. " loop error: " .. tostring(err)) end
			task.wait(interval)
		end
	end)
end

local function stopLoop(name)
	loops[name] = nil
end

local function connect(event, fn)
	if not event then return nil end
	local conn = event:Connect(fn)
	table.insert(connections, conn)
	return conn
end

local function disconnectAll()
	for _, c in ipairs(connections) do
		if c and c.Connected then c:Disconnect() end
	end
	connections = {}
	for k in pairs(loops) do loops[k] = nil end
end

-- Unload function
local function unload()
	disconnectAll()
	if win and win.Destroy then win:Destroy() end
	getgenv().SnowyStudiosUnload = nil
end
getgenv().SnowyStudiosUnload = unload

-- Create window
local win = lib:Window({
	Subtitle = "Bid For An Egg!",
	Logo = "rbxassetid://123802801726537",
	Keybind = Enum.KeyCode.RightControl,
	Width = 720,
	Height = 600,
	MinHeight = 340,
	MaxHeight = 700
})

print("SnowyStudios loaded for 85834455114754")

-- ==================== TAB: AUTO ACTIONS ====================
local autoTab = win:Tab({ Name = "Auto Actions", Icon = "zap", Description = "Automated gameplay loops" })
local autoMain = autoTab:Section({ Title = "Main Automation", Column = 1 })
local autoBidding = autoTab:Section({ Title = "Bidding Automation", Column = 1 })
local autoRolling = autoTab:Section({ Title = "Rolling Automation", Column = 2 })
local autoMisc = autoTab:Section({ Title = "Misc Automation", Column = 2 })

-- Auto Enter Table
local autoEnterEnabled = false
local autoEnterInterval = 5
autoMain:Toggle({
	Text = "Auto Enter Table",
	Default = false,
	Flag = "QOL_AutoEnter",
	Callback = function(v)
		autoEnterEnabled = v
		if v then
			startLoop("AutoEnter", autoEnterInterval, function()
				if Remotes.EnterRequest and not onCooldown("EnterRequest", 2) then
					safeFire(Remotes.EnterRequest)
				end
			end)
		else
			stopLoop("AutoEnter")
		end
	end
})
autoMain:Slider({
	Text = "Enter Check Interval (s)",
	Min = 1,
	Max = 30,
	Default = 5,
	Decimals = 1,
	Suffix = "s",
	Flag = "QOL_AutoEnterInterval",
	Callback = function(v) autoEnterInterval = v end
})

-- Auto Decision (accept/deny)
local autoDecisionEnabled = false
local autoDecisionChoice = "Accept" -- Accept or Deny
autoMain:Toggle({
	Text = "Auto Decision",
	Default = false,
	Flag = "QOL_AutoDecision",
	Callback = function(v)
		autoDecisionEnabled = v
		if v and Remotes.DecisionRequest then
			connect(Remotes.DecisionRequest.OnClientEvent, function(data)
				if autoDecisionEnabled and not onCooldown("DecisionRequest", 1) then
					local choice = autoDecisionChoice == "Accept" and true or false
					safeFire(Remotes.DecisionRequest, choice)
				end
			end)
		end
	end
})
autoMain:Dropdown({
	Text = "Decision Choice",
	Options = {"Accept", "Deny"},
	Default = "Accept",
	Flag = "QOL_DecisionChoice",
	Callback = function(v) autoDecisionChoice = v end
})

-- Auto Bid
local autoBidEnabled = false
local autoBidAmount = 100000
local autoBidMax = 1000000
local autoBidInterval = 3
autoBidding:Toggle({
	Text = "Auto Bid",
	Default = false,
	Flag = "QOL_AutoBid",
	Callback = function(v)
		autoBidEnabled = v
		if v then
			startLoop("AutoBid", autoBidInterval, function()
				if Remotes.BidRequest and not onCooldown("BidRequest", 1) then
					local money = MoneyStat and MoneyStat.Value or 0
					local bid = math.min(autoBidAmount, autoBidMax, money * 0.5)
					if bid > 0 then
						safeFire(Remotes.BidRequest, bid)
					end
				end
			end)
		else
			stopLoop("AutoBid")
		end
	end
})
autoBidding:Slider({
	Text = "Base Bid Amount",
	Min = 1000,
	Max = 10000000,
	Default = 100000,
	Decimals = 0,
	Suffix = "$",
	Flag = "QOL_AutoBidAmount",
	Callback = function(v) autoBidAmount = v end
})
autoBidding:Slider({
	Text = "Max Bid Cap",
	Min = 1000,
	Max = 100000000,
	Default = 1000000,
	Decimals = 0,
	Suffix = "$",
	Flag = "QOL_AutoBidMax",
	Callback = function(v) autoBidMax = v end
})
autoBidding:Slider({
	Text = "Bid Interval (s)",
	Min = 0.5,
	Max = 10,
	Default = 3,
	Decimals = 1,
	Suffix = "s",
	Flag = "QOL_AutoBidInterval",
	Callback = function(v) autoBidInterval = v end
})

-- Auto Hidden Bid
local autoHiddenBidEnabled = false
local autoHiddenBidAmount = 50000
autoBidding:Toggle({
	Text = "Auto Hidden Bid",
	Default = false,
	Flag = "QOL_AutoHiddenBid",
	Callback = function(v)
		autoHiddenBidEnabled = v
		if v then
			startLoop("AutoHiddenBid", 5, function()
				if Remotes.HiddenBidRequest and not onCooldown("HiddenBidRequest", 2) then
					local money = MoneyStat and MoneyStat.Value or 0
					local bid = math.min(autoHiddenBidAmount, money * 0.3)
					if bid > 0 then
						safeFire(Remotes.HiddenBidRequest, bid)
					end
				end
			end)
		else
			stopLoop("AutoHiddenBid")
		end
	end
})
autoBidding:Slider({
	Text = "Hidden Bid Amount",
	Min = 1000,
	Max = 10000000,
	Default = 50000,
	Decimals = 0,
	Suffix = "$",
	Flag = "QOL_HiddenBidAmount",
	Callback = function(v) autoHiddenBidAmount = v end
})

-- Auto Lucky Roll Purchase
local autoLuckyRollEnabled = false
local autoLuckyRollInterval = 30
autoRolling:Toggle({
	Text = "Auto Purchase Lucky Roll",
	Default = false,
	Flag = "QOL_AutoLuckyRoll",
	Callback = function(v)
		autoLuckyRollEnabled = v
		if v then
			startLoop("AutoLuckyRoll", autoLuckyRollInterval, function()
				if Remotes.LuckyRollPurchased and not onCooldown("LuckyRollPurchased", 5) then
					safeFire(Remotes.LuckyRollPurchased)
				end
			end)
		else
			stopLoop("AutoLuckyRoll")
		end
	end
})
autoRolling:Slider({
	Text = "Purchase Interval (s)",
	Min = 5,
	Max = 300,
	Default = 30,
	Decimals = 0,
	Suffix = "s",
	Flag = "QOL_LuckyRollInterval",
	Callback = function(v) autoLuckyRollInterval = v end
})

-- Auto Claim Offline Earnings
local autoClaimOfflineEnabled = false
local autoClaimOfflineInterval = 60
autoMisc:Toggle({
	Text = "Auto Claim Offline Earnings",
	Default = false,
	Flag = "QOL_AutoClaimOffline",
	Callback = function(v)
		autoClaimOfflineEnabled = v
		if v then
			startLoop("AutoClaimOffline", autoClaimOfflineInterval, function()
				if Remotes.ClaimOfflineEarnings and not onCooldown("ClaimOfflineEarnings", 10) then
					safeFire(Remotes.ClaimOfflineEarnings)
				end
				if Remotes.Claim10OfflineEarnings and not onCooldown("Claim10OfflineEarnings", 10) then
					safeFire(Remotes.Claim10OfflineEarnings)
				end
			end)
		else
			stopLoop("AutoClaimOffline")
		end
	end
})
autoMisc:Slider({
	Text = "Claim Interval (s)",
	Min = 10,
	Max = 600,
	Default = 60,
	Decimals = 0,
	Suffix = "s",
	Flag = "QOL_ClaimOfflineInterval",
	Callback = function(v) autoClaimOfflineInterval = v end
})

-- Auto Collect All
local autoCollectEnabled = false
autoMisc:Toggle({
	Text = "Auto Collect All (Collection)",
	Default = false,
	Flag = "QOL_AutoCollectAll",
	Callback = function(v)
		autoCollectEnabled = v
		if v then
			startLoop("AutoCollectAll", 30, function()
				if Remotes.CollectAll and not onCooldown("CollectAll", 5) then
					safeFire(Remotes.CollectAll)
				end
			end)
		else
			stopLoop("AutoCollectAll")
		end
	end
})

-- Auto Play Again
local autoPlayAgainEnabled = false
autoMisc:Toggle({
	Text = "Auto Play Again",
	Default = false,
	Flag = "QOL_AutoPlayAgain",
	Callback = function(v)
		autoPlayAgainEnabled = v
		if v and Remotes.PlayAgainRequest then
			connect(Remotes.MatchEnded.OnClientEvent, function()
				if autoPlayAgainEnabled and not onCooldown("PlayAgainRequest", 3) then
					safeFire(Remotes.PlayAgainRequest)
				end
			end)
		end
	end
})

-- ==================== TAB: ECONOMY & STATS ====================
local ecoTab = win:Tab({ Name = "Economy & Stats", Icon = "coins", Description = "Money, rebirths, luck, and upgrades" })
local ecoMoney = ecoTab:Section({ Title = "Money & Stats", Column = 1 })
local ecoRebirth = ecoTab:Section({ Title = "Rebirth System", Column = 1 })
local ecoLuck = ecoTab:Section({ Title = "Luck Upgrades", Column = 2 })
local ecoChairs = ecoTab:Section({ Title = "Chair Shop", Column = 2 })

-- Money display
local moneyLabel = ecoMoney:Label("Money: $0")
local winsLabel = ecoMoney:Label("Wins: 0")
local function updateMoneyLabel()
	if MoneyStat then
		moneyLabel.Text = "Money: $" .. tostring(MoneyStat.Value)
	else
		moneyLabel.Text = "Money: $0"
	end
end
local function updateWinsLabel()
	if WinsStat then
		winsLabel.Text = "Wins: " .. tostring(WinsStat.Value)
	else
		winsLabel.Text = "Wins: 0"
	end
end
connect(MoneyStat and MoneyStat:GetPropertyChangedSignal("Value"), function()
	updateMoneyLabel()
end)
connect(WinsStat and WinsStat:GetPropertyChangedSignal("Value"), function()
	updateWinsLabel()
end)
updateMoneyLabel()
updateWinsLabel()

-- Cash Boost display
local cashBoostLabel = ecoMoney:Label("Cash Boost: 0%")
if Remotes.CashBoostUpdated then
	connect(Remotes.CashBoostUpdated.OnClientEvent, function(val)
		cashBoostLabel.Text = "Cash Boost: " .. tostring(val) .. "%"
	end)
end

-- Rebirth
local autoRebirthEnabled = false
local rebirthThreshold = 1000000
ecoRebirth:Toggle({
	Text = "Auto Rebirth",
	Default = false,
	Flag = "QOL_AutoRebirth",
	Callback = function(v)
		autoRebirthEnabled = v
		if v then
			startLoop("AutoRebirth", 10, function()
				if Remotes.RebirthRequest and not onCooldown("RebirthRequest", 5) then
					local money = MoneyStat and MoneyStat.Value or 0
					if money >= rebirthThreshold then
						safeFire(Remotes.RebirthRequest)
					end
				end
			end)
		else
			stopLoop("AutoRebirth")
		end
	end
})
ecoRebirth:Slider({
	Text = "Rebirth Money Threshold",
	Min = 100000,
	Max = 1000000000,
	Default = 1000000,
	Decimals = 0,
	Suffix = "$",
	Flag = "QOL_RebirthThreshold",
	Callback = function(v) rebirthThreshold = v end
})
ecoRebirth:Button({
	Text = "Rebirth Now",
	ButtonText = "Rebirth",
	Callback = function()
		if Remotes.RebirthRequest and not onCooldown("RebirthRequest", 2) then
			safeFire(Remotes.RebirthRequest)
		end
	end
})
ecoRebirth:Button({
	Text = "Skip Rebirth",
	ButtonText = "Skip",
	Callback = function()
		if Remotes.SkipRebirthRequest and not onCooldown("SkipRebirthRequest", 2) then
			safeFire(Remotes.SkipRebirthRequest)
		end
	end
})

-- Rebirth info display
local rebirthLabel = ecoRebirth:Label("Rebirths: 0")
if Remotes.RebirthUpdated then
	connect(Remotes.RebirthUpdated.OnClientEvent, function(val)
		rebirthLabel.Text = "Rebirths: " .. tostring(val)
	end)
end

-- Luck Upgrades
local autoLuckUpgradeEnabled = false
local luckUpgradeMaxLevel = 10
ecoLuck:Toggle({
	Text = "Auto Purchase Luck Upgrade",
	Default = false,
	Flag = "QOL_AutoLuckUpgrade",
	Callback = function(v)
		autoLuckUpgradeEnabled = v
		if v then
			startLoop("AutoLuckUpgrade", 15, function()
				if Remotes.PurchaseLuckUpgrade and not onCooldown("PurchaseLuckUpgrade", 3) then
					safeFire(Remotes.PurchaseLuckUpgrade)
				end
			end)
		else
			stopLoop("AutoLuckUpgrade")
		end
	end
})
ecoLuck:Slider({
	Text = "Max Luck Level",
	Min = 1,
	Max = 100,
	Default = 10,
	Decimals = 0,
	Flag = "QOL_MaxLuckLevel",
	Callback = function(v) luckUpgradeMaxLevel = v end
})
ecoLuck:Button({
	Text = "Purchase Luck Upgrade",
	ButtonText = "Buy",
	Callback = function()
		if Remotes.PurchaseLuckUpgrade and not onCooldown("PurchaseLuckUpgrade", 1) then
			safeFire(Remotes.PurchaseLuckUpgrade)
		end
	end
})

local luckLabel = ecoLuck:Label("Luck: 0%")
if Remotes.LuckUpdated then
	connect(Remotes.LuckUpdated.OnClientEvent, function(val)
		luckLabel.Text = "Luck: " .. tostring(val) .. "%"
	end)
end

-- Chair Shop
local autoBuyChairEnabled = false
ecoChairs:Toggle({
	Text = "Auto Buy Chairs (Standard)",
	Default = false,
	Flag = "QOL_AutoBuyChair",
	Callback = function(v)
		autoBuyChairEnabled = v
		if v then
			startLoop("AutoBuyChair", 30, function()
				if Remotes.PurchaseChair and not onCooldown("PurchaseChair", 5) then
					safeFire(Remotes.PurchaseChair)
				end
			end)
		else
			stopLoop("AutoBuyChair")
		end
	end
})
ecoChairs:Button({
	Text = "Buy Standard Chair",
	ButtonText = "Buy",
	Callback = function()
		if Remotes.PurchaseChair and not onCooldown("PurchaseChair", 1) then
			safeFire(Remotes.PurchaseChair)
		end
	end
})
ecoChairs:Button({
	Text = "Buy Special Chair",
	ButtonText = "Buy Special",
	Callback = function()
		if Remotes.PurchaseSpecialChair and not onCooldown("PurchaseSpecialChair", 1) then
			safeFire(Remotes.PurchaseSpecialChair)
		end
	end
})
ecoChairs:Button({
	Text = "Equip Best Chair",
	ButtonText = "Equip",
	Callback = function()
		if Remotes.EquipChair and not onCooldown("EquipChair", 1) then
			safeFire(Remotes.EquipChair)
		end
	end
})

-- ==================== TAB: INVENTORY ====================
local invTab = win:Tab({ Name = "Inventory", Icon = "package", Description = "Inventory management, selling, equipping" })
local invAuto = invTab:Section({ Title = "Auto Inventory", Column = 1 })
local invActions = invTab:Section({ Title = "Manual Actions", Column = 1 })
local invFav = invTab:Section({ Title = "Favorites & Equip", Column = 2 })

-- Auto Sell
local autoSellEnabled = false
local autoSellThreshold = 10000 -- sell items worth less than this
local autoSellInterval = 20
invAuto:Toggle({
	Text = "Auto Sell Low Value Items",
	Default = false,
	Flag = "QOL_AutoSell",
	Callback = function(v)
		autoSellEnabled = v
		if v then
			startLoop("AutoSell", autoSellInterval, function()
				if Remotes.SellItem and not onCooldown("SellItem", 2) then
					-- Note: We don't have item list from evidence; this is a placeholder
					-- Would need RequestInventory to get items, then filter
					safeFire(Remotes.RequestInventory)
				end
			end)
		else
			stopLoop("AutoSell")
		end
	end
})
invAuto:Slider({
	Text = "Sell Check Interval (s)",
	Min = 5,
	Max = 120,
	Default = 20,
	Decimals = 0,
	Suffix = "s",
	Flag = "QOL_AutoSellInterval",
	Callback = function(v) autoSellInterval = v end
})
invAuto:Slider({
	Text = "Value Threshold",
	Min = 100,
	Max = 1000000,
	Default = 10000,
	Decimals = 0,
	Suffix = "$",
	Flag = "QOL_SellThreshold",
	Callback = function(v) autoSellThreshold = v end
})

-- Sell All
invActions:Button({
	Text = "Sell All Items",
	ButtonText = "Sell All",
	Callback = function()
		if Remotes.SellAll and not onCooldown("SellAll", 2) then
			safeFire(Remotes.SellAll)
		end
	end
})

-- Request Inventory Refresh
invActions:Button({
	Text = "Refresh Inventory",
	ButtonText = "Refresh",
	Callback = function()
		if Remotes.RequestInventory and not onCooldown("RequestInventory", 1) then
			safeFire(Remotes.RequestInventory)
		end
	end
})

-- Auto Equip Best Brainrot
local autoEquipBrainrotEnabled = false
invFav:Toggle({
	Text = "Auto Equip Best Brainrot",
	Default = false,
	Flag = "QOL_AutoEquipBrainrot",
	Callback = function(v)
		autoEquipBrainrotEnabled = v
		if v then
			startLoop("AutoEquipBrainrot", 30, function()
				if Remotes.EquipBrainrot and not onCooldown("EquipBrainrot", 5) then
					safeFire(Remotes.EquipBrainrot)
				end
			end)
		else
			stopLoop("AutoEquipBrainrot")
		end
	end
})

-- Toggle Favorite (would need item ID)
invFav:Input({
	Text = "Toggle Favorite (Item ID)",
	Placeholder = "Enter item ID",
	Flag = "QOL_FavItemId",
	Callback = function(text)
		if Remotes.ToggleFavourite and text and #text > 0 and not onCooldown("ToggleFavourite", 1) then
			safeFire(Remotes.ToggleFavourite, text)
		end
	end
})

-- ==================== TAB: BIDDING & ENTRY ====================
local bidTab = win:Tab({ Name = "Bidding & Entry", Icon = "gavel", Description = "Table bidding, hidden bids, match controls" })
local bidMain = bidTab:Section({ Title = "Bid Controls", Column = 1 })
local bidHidden = bidTab:Section({ Title = "Hidden Bid", Column = 1 })
local bidMatch = bidTab:Section({ Title = "Match Controls", Column = 2 })
local bidInfo = bidTab:Section({ Title = "Info Display", Column = 2 })

-- Manual Bid
bidMain:Input({
	Text = "Place Bid Amount",
	Placeholder = "Enter bid amount",
	Flag = "QOL_ManualBidAmount",
	Callback = function(text)
		local amt = tonumber(text)
		if amt and Remotes.BidRequest and not onCooldown("BidRequest", 1) then
			safeFire(Remotes.BidRequest, amt)
		end
	end
})

-- Bid Update Listener
local currentBidLabel = bidInfo:Label("Current Bid: $0")
local myBidLabel = bidInfo:Label("My Bid: $0")
if Remotes.BidUpdate then
	connect(Remotes.BidUpdate.OnClientEvent, function(data)
		if data and data.current then currentBidLabel.Text = "Current Bid: $" .. tostring(data.current) end
		if data and data.my then myBidLabel.Text = "My Bid: $" .. tostring(data.my) end
	end)
end

-- Hidden Bid
bidHidden:Input({
	Text = "Place Hidden Bid",
	Placeholder = "Enter hidden bid amount",
	Flag = "QOL_HiddenBidInput",
	Callback = function(text)
		local amt = tonumber(text)
		if amt and Remotes.HiddenBidRequest and not onCooldown("HiddenBidRequest", 1) then
			safeFire(Remotes.HiddenBidRequest, amt)
		end
	end
})

-- Match Controls
bidMatch:Button({
	Text = "Request Match State",
	ButtonText = "Get State",
	Callback = function()
		if Remotes.GetMatchState and not onCooldown("GetMatchState", 2) then
			local ok, res = safeInvoke(Remotes.GetMatchState)
			if ok then
				warn("Match State: " .. tostring(res))
			end
		end
	end
})

bidMatch:Button({
	Text = "Get Table Mode",
	ButtonText = "Get Mode",
	Callback = function()
		if Remotes.GetTableMode and not onCooldown("GetTableMode", 2) then
			local ok, res = safeInvoke(Remotes.GetTableMode)
			if ok then
				warn("Table Mode: " .. tostring(res))
			end
		end
	end
})

bidMatch:Dropdown({
	Text = "Set Table Mode",
	Options = {"Standard", "Lucky", "Witched", "Summer", "Trophy", "Monster", "Anime", "Egg"},
	Default = "Standard",
	Flag = "QOL_SetTableMode",
	Callback = function(mode)
		if Remotes.SetTableMode and not onCooldown("SetTableMode", 2) then
			safeFire(Remotes.SetTableMode, mode)
		end
	end
})

-- Match event listeners
if Remotes.MatchStarted then
	connect(Remotes.MatchStarted.OnClientEvent, function(data)
		warn("Match Started: " .. tostring(data))
	end)
end
if Remotes.MatchEnded then
	connect(Remotes.MatchEnded.OnClientEvent, function(data)
		warn("Match Ended: " .. tostring(data))
	end)
end
if Remotes.MatchResolved then
	connect(Remotes.MatchResolved.OnClientEvent, function(data)
		warn("Match Resolved: " .. tostring(data))
	end)
end

-- ==================== TAB: UI UTILITIES ====================
local uiTab = win:Tab({ Name = "UI Utilities", Icon = "monitor", Description = "GUI automation, codes, notifications" })
local uiCodes = uiTab:Section({ Title = "Codes", Column = 1 })
local uiAutoGui = uiTab:Section({ Title = "Auto GUI Handling", Column = 1 })
local uiNotify = uiTab:Section({ Title = "Notifications", Column = 2 })
local uiMisc = uiTab:Section({ Title = "Misc", Column = 2 })

-- Codes
uiCodes:Input({
	Text = "Redeem Code",
	Placeholder = "Enter code",
	Flag = "QOL_CodeInput",
	Callback = function(code)
		if code and #code > 0 then
			-- No specific code remote evidenced; would need to find it
			win:Notify({ Type = "info", Title = "Codes", Text = "Code redemption remote not evidenced", Duration = 3 })
		end
	end
})
uiCodes:Button({
	Text = "Open Codes Frame",
	ButtonText = "Open",
	Callback = function()
		if CodesFrame then
			CodesFrame.Visible = not CodesFrame.Visible
		end
	end
})

-- Auto Close Confirm Frames
local autoCloseConfirm = false
uiAutoGui:Toggle({
	Text = "Auto Close Confirm Frames",
	Default = false,
	Flag = "QOL_AutoCloseConfirm",
	Callback = function(v)
		autoCloseConfirm = v
		if v and ConfirmFrame then
			connect(ConfirmFrame:GetPropertyChangedSignal("Visible"), function()
				if ConfirmFrame.Visible and autoCloseConfirm then
					task.wait(0.5)
					local cancelBtn = ConfirmFrame:FindFirstChild("Content", true) and ConfirmFrame.Content:FindFirstChild("CancelButton")
					if cancelBtn then
						cancelBtn:Activate()
					end
				end
			end)
		end
	end
})

-- Auto Claim Group Reward
local autoGroupReward = false
uiAutoGui:Toggle({
	Text = "Auto Claim Group Reward",
	Default = false,
	Flag = "QOL_AutoGroupReward",
	Callback = function(v)
		autoGroupReward = v
		if v then
			startLoop("AutoGroupReward", 60, function()
				if Remotes.ClaimGroupReward and not onCooldown("ClaimGroupReward", 10) then
					safeFire(Remotes.ClaimGroupReward)
				end
			end)
		else
			stopLoop("AutoGroupReward")
		end
	end
})

-- Notification Settings
local notifyMoney = true
local notifyBids = true
local notifyMatches = true
uiNotify:Toggle({
	Text = "Notify Money Changes",
	Default = true,
	Flag = "QOL_NotifyMoney",
	Callback = function(v) notifyMoney = v end
})
uiNotify:Toggle({
	Text = "Notify Bid Updates",
	Default = true,
	Flag = "QOL_NotifyBids",
	Callback = function(v) notifyBids = v end
})
uiNotify:Toggle({
	Text = "Notify Match Events",
	Default = true,
	Flag = "QOL_NotifyMatches",
	Callback = function(v) notifyMatches = v end
})

if Remotes.MoneyBroadcast then
	connect(Remotes.MoneyBroadcast.OnClientEvent, function(val)
		if notifyMoney then
			win:Notify({ Type = "success", Title = "Money Update", Text = "New balance: $" .. tostring(val), Duration = 3 })
		end
	end)
end

if Remotes.GlobalAnnouncement then
	connect(Remotes.GlobalAnnouncement.OnClientEvent, function(msg)
		win:Notify({ Type = "info", Title = "Announcement", Text = tostring(msg), Duration = 5 })
	end)
end

-- Quick Chat
uiMisc:Input({
	Text = "Send Quick Chat",
	Placeholder = "Message",
	Flag = "QOL_QuickChatMsg",
	Callback = function(msg)
		if msg and #msg > 0 and Remotes.QuickChat and not onCooldown("QuickChat", 1) then
			safeFire(Remotes.QuickChat, msg)
		end
	end
})

-- Revenge Purchase
uiMisc:Button({
	Text = "Purchase Revenge",
	ButtonText = "Buy Revenge",
	Callback = function()
		if Remotes.RevengePurchased and not onCooldown("RevengePurchased", 2) then
			safeFire(Remotes.RevengePurchased)
		end
	end
})

-- ==================== TAB: UI SETTINGS ====================
local settingsTab = win:Tab({ Name = "UI Settings", Icon = "settings", Description = "Keybind, unload, diagnostics" })
local settingsMain = settingsTab:Section({ Title = "Settings", Column = 1 })
local settingsDiag = settingsTab:Section({ Title = "Diagnostics", Column = 1 })

settingsMain:Keybind({
	Text = "Toggle UI Keybind",
	Default = Enum.KeyCode.RightControl,
	Mode = "Toggle",
	Flag = "QOL_UIKeybind",
	OnChanged = function(key)
		win:SetKeybind(key)
	end
})

settingsMain:Button({
	Text = "Unload Script",
	ButtonText = "Unload",
	Callback = function()
		unload()
	end
})

-- Diagnostics
local diagRemotes = 0
for _ in pairs(Remotes) do diagRemotes = diagRemotes + 1 end
settingsDiag:Label("Remotes Resolved: " .. diagRemotes)
settingsDiag:Label("Leaderstats: " .. (MoneyStat and "Money✓" or "Money✗") .. " " .. (WinsStat and "Wins✓" or "Wins✗"))
settingsDiag:Label("Main GUI: " .. (FullGameGUI and "Found" or "Missing"))
settingsDiag:Label("Bid GUI: " .. (BidScreenGui and "Found" or "Missing"))

-- Connection/Loop counters
local diagConnLabel = settingsDiag:Label("Active Connections: 0")
local diagLoopLabel = settingsDiag:Label("Active Loops: 0")
startLoop("DiagUpdate", 2, function()
	diagConnLabel.Text = "Active Connections: " .. #connections
	local loopCount = 0
	for _ in pairs(loops) do loopCount = loopCount + 1 end
	diagLoopLabel.Text = "Active Loops: " .. loopCount
end)

-- Cleanup on player leaving
LocalPlayer.AncestryChanged:Connect(function(_, parent)
	if not parent then unload() end
end)