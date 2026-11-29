-- Sweep The Moon | Safe diagnostics edition
-- Read-only replacement. No gameplay automation is claimed or attempted.
local libraryUrl = "https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi"
local prior = getgenv().SnowyStudiosUnload
if type(prior) == "function" then pcall(prior) end
local ok, lib = pcall(function() return loadstring(game:HttpGet(libraryUrl))() end)
if not ok or type(lib) ~= "table" or type(lib.Window) ~= "function" then
    warn("Snowy UI unavailable; cannot display diagnostic panel")
    return
end
local win
local function unload()
    if win and win.Destroy then pcall(function() win:Destroy() end) end
    getgenv().SnowyStudiosUnload = nil
end
getgenv().SnowyStudiosUnload = unload
win = lib:Window({Subtitle="Sweep The Moon - Read-Only Diagnostics", Keybind=Enum.KeyCode.RightControl,
    Width=720, Height=600, MinHeight=340, MaxHeight=700})
local tab = win:Tab({Name="Game Inspection", Icon="search"})
local sec = tab:Section({Title="Read-only checks", Column=1})
local function check(name)
    local rs = game:GetService("ReplicatedStorage")
    local remotes = rs:FindFirstChild("Remotes")
    if not remotes then
        warn("[Sweep Diagnostics] ReplicatedStorage.Remotes not found")
        return
    end
    local obj = remotes:FindFirstChild(name)
    if not obj then
        warn("[Sweep Diagnostics] Missing object: " .. name)
    else
        print("[Sweep Diagnostics] " .. name .. " is a " .. obj.ClassName ..
              "; presence does not confirm direction, arguments or behavior")
    end
end
sec:Button({Text="Inspect Collect_Money", ButtonText="Inspect", Callback=function()
    check("Collect_Money")
end})
sec:Button({Text="Inspect LobbyShop_Open", ButtonText="Inspect", Callback=function()
    check("LobbyShop_Open")
end})
local settings = win:Tab({Name="UI Settings", Icon="settings"})
local controls = settings:Section({Title="Settings", Column=1})
controls:Button({Text="Unload Script", ButtonText="Unload", Callback=function() unload() end})
print("Sweep The Moon read-only diagnostics loaded. No remotes will be fired.")
